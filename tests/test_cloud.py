"""Supabase sign-in and storage, against an in-memory stand-in for the service."""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from app import cloud
from tests.test_app import app, click, hint_texts, metrics, submit  # noqa: F401  (fixture)

DEFAULTS = {"issues": {"attempts_seen": 1, "hint_level": 0, "status": "open", "resolved_at": None}}


class Query:
    def __init__(self, rows, name, owner):
        self.rows, self.name, self.owner = rows, name, owner
        self.filters, self.change, self.new = [], None, None

    def select(self, *_):
        return self

    def insert(self, row):
        self.new = row
        return self

    def update(self, change):
        self.change = change
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def order(self, column, desc=False):
        self.rows.sort(key=lambda r: r.get(column, 0), reverse=desc)
        return self

    def limit(self, _):
        return self

    def execute(self):
        if self.new is not None:
            assert self.new["user_id"] == self.owner  # what row level security enforces
            row = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(),
                   **DEFAULTS.get(self.name, {}), **self.new}
            self.rows.append(row)
            return SimpleNamespace(data=[row])
        found = [r for r in self.rows if r["user_id"] == self.owner
                 and all(r.get(c) == v for c, v in self.filters)]
        if self.change is not None:
            for row in found:
                row.update(self.change)
        return SimpleNamespace(data=[dict(r) for r in found])


class FakeSupabase:
    """One shared 'project'; each client sees only its signed-in student's rows."""

    def __init__(self):
        self.users, self.tables, self.down = {}, {}, False

    def client(self):
        project = self
        state = {"user": None}

        def answer(user_id):
            state["user"] = user_id
            return SimpleNamespace(session=object(), user=SimpleNamespace(id=user_id))

        def sign_up(c):
            project.users[c["email"]] = (c["password"], str(uuid.uuid4()))
            return answer(project.users[c["email"]][1])

        def sign_in(c):
            password, user_id = project.users.get(c["email"], (None, None))
            if password != c["password"]:
                error = Exception()
                error.message = "Invalid login credentials"
                raise error
            return answer(user_id)

        def table(name):
            if project.down:
                raise ConnectionError("paused")
            return Query(project.tables.setdefault(name, []), name, state["user"])

        auth = SimpleNamespace(sign_up=sign_up, sign_in_with_password=sign_in,
                               sign_out=lambda: None)
        return SimpleNamespace(auth=auth, table=table)


def start(app, monkeypatch):  # noqa: F811
    project = FakeSupabase()
    monkeypatch.setattr(cloud, "make_client", project.client)
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "test-anon-key")
    app.run()
    return project


def enter(app, email, button):  # noqa: F811
    next(t for t in app.text_input if t.key == "name").set_value(email)
    next(t for t in app.text_input if t.key == "password").set_value("example-pass-1")
    click(app, button)


def test_cloud_account_keeps_its_own_history(app, monkeypatch):  # noqa: F811
    project = start(app, monkeypatch)
    enter(app, "ada@example.com", "Create account")
    submit(app, "print(missing)\n")
    click(app, "Get a hint")
    assert len(hint_texts(app)) == 1
    assert [r["hint_level"] for r in project.tables["issues"]] == [1]
    assert metrics(app)["Mistakes tracked"] == "1"
    click(app, "Sign out")
    assert not metrics(app)  # the guest sees none of it
    enter(app, "bob@example.com", "Create account")
    assert not metrics(app)
    click(app, "Sign out")
    enter(app, "ada@example.com", "Sign in")
    assert metrics(app)["Mistakes tracked"] == "1"


def test_wrong_password_and_non_email_are_refused(app, monkeypatch):  # noqa: F811
    start(app, monkeypatch)
    enter(app, "ada@example.com", "Sign in")
    assert any("Invalid login credentials" in c.value for c in app.caption)
    enter(app, "ada", "Create account")
    assert any("Enter an email" in c.value for c in app.caption)


def test_database_going_down_does_not_break_the_page(app, monkeypatch):  # noqa: F811
    project = start(app, monkeypatch)
    enter(app, "ada@example.com", "Create account")
    project.down = True
    submit(app, "print(missing)\n")
    assert any("cannot be reached" in e.value for e in app.error)
    assert any("cannot be reached" in w.value for w in app.warning)
    click(app, "Sign out")
    submit(app, "print(missing)\n")
    assert metrics(app)["Mistakes tracked"] == "1"  # guest still works
