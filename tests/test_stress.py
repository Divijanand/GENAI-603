"""Hostile inputs, many users at once, and checking the AI's claims by running code."""
import json
import threading

import pytest

import ai.llm_feedback
from ai.code_mentor_pipeline import analyze_code
from ai.run_calls import run_calls
from ai.submission_service import MAX_EXPLAINED, process_submission
from app import practice
from app.logic_check import verdict
from database.repo_sqlite import SqliteRepo
from database.tracker import Finding, MistakeTracker
from tests.test_app import app, click, metrics, submit  # noqa: F401  (fixture)


@pytest.fixture
def offline(monkeypatch):
    prompts = []

    def gemini(prompt):
        prompts.append(prompt)
        raise KeyError("GEMINI_API_KEY")

    monkeypatch.setattr(ai.llm_feedback, "request_gemini", gemini)
    return prompts


def test_many_students_at_once_lose_nothing(tmp_path):
    tracker = MistakeTracker(SqliteRepo(str(tmp_path / "busy.db")))
    errors = []

    def student(number):
        try:
            for round_ in range(20):
                session = tracker.start_session(f"u{number}")
                for _ in range(3):
                    tracker.submit_attempt(session, f"u{number}", "x",
                                           [Finding("name", "F821", "m", f"v{round_}")])
                tracker.dashboard(f"u{number}")
        except Exception as error:  # collected so the test can show it
            errors.append(repr(error))

    threads = [threading.Thread(target=student, args=(n,)) for n in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert [len(tracker.repo.user_issues(f"u{n}")) for n in range(10)] == [20] * 10


@pytest.mark.parametrize("code", ["x = '\ud800'\n", "x = " + "1+" * 9000 + "1\n", "x\x00 = 1\n"],
                         ids=["surrogate", "deeply-nested", "null-byte"])
def test_hostile_code_is_reviewed_not_crashed(offline, code):
    tracker = MistakeTracker(SqliteRepo())
    process_submission("u", tracker.start_session("u"), code, tracker)


def test_hundreds_of_mistakes_make_a_small_prompt(offline):
    tracker = MistakeTracker(SqliteRepo())
    code = "".join(f"print(a{i})\n" for i in range(300))
    details = process_submission("u", tracker.start_session("u"), code, tracker)
    assert len(details["findings"]) == 300  # all recorded
    assert len(details["explained"]["issues"]) == MAX_EXPLAINED
    assert len(offline[0]) < len(code) + 6000


def test_review_prompt_remembers_past_mistakes(offline):
    tracker = MistakeTracker(SqliteRepo())
    process_submission("u", tracker.start_session("u"), "print(a)\n", tracker)
    process_submission("u", tracker.start_session("u"), "print(b)\n", tracker)
    process_submission("v", tracker.start_session("v"), "print(c)\n", tracker)
    assert "past mistakes: name" in offline[1]
    assert "past mistakes" not in offline[0] + offline[2]  # one student's history only


def test_run_calls_reports_what_really_happens():
    code = "def double(x):\n    return x + x\n\ndef crash(a):\n    return a[5]\n"
    runs = run_calls(code, [{"function": "double", "args": [2], "expected": 4},
                            {"function": "double", "args": [3], "expected": 9},
                            {"function": "crash", "args": [[1]], "expected": 1}])
    assert [r["ok"] for r in runs] == [True, False, False]
    assert runs[1]["got"] == "6" and "IndexError" in runs[2]["got"]


def test_run_calls_stops_an_endless_loop_and_ignores_unknown_names():
    code = "def spin(x):\n    while True:\n        pass\n"
    [run] = run_calls(code, [{"function": "spin", "args": [1], "expected": 1}], timeout=2)
    assert not run["ok"] and "endless loop" in run["got"]
    assert run_calls(code, [{"function": "__import__", "args": ["os"], "expected": 1}]) == []


def test_logic_check_shows_the_failing_call(app, monkeypatch):  # noqa: F811
    reply = {"problem_found": False, "hints": [],
             "calls": [{"function": "add", "args": [5, 2], "expected": 7}]}
    monkeypatch.setattr(practice, "request_gemini", lambda prompt: json.dumps(reply))
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    app.run()
    submit(app, "def add(a, b):\n    return a - b\n")
    click(app, "Check my logic")  # the model says fine, running it says otherwise
    assert any("add(5, 2)" in h.proto.body and 'class="cm-got">3<' in h.proto.body
               for h in app.get("html"))


def sign_in(at, name, password):
    # Both boxes are in one form, so they are sent together with the click.
    next(t for t in at.text_input if t.key == "name").set_value(name)
    next(t for t in at.text_input if t.key == "password").set_value(password)
    click(at, "Sign in or create")


def notes(at):
    return " ".join(c.value for c in at.caption)


def test_each_account_has_its_own_history_and_needs_its_password(app):  # noqa: F811
    sign_in(app, "Ada", "example-pass-1")
    submit(app, "print(missing)\n")
    assert metrics(app)["Mistakes tracked"] == "1"
    click(app, "Sign out")
    assert not metrics(app) and app.text_area[0].value == ""
    sign_in(app, "ada", "not-the-password")
    assert "does not match" in notes(app) and not metrics(app)
    sign_in(app, " ADA ", "example-pass-1")
    assert metrics(app)["Mistakes tracked"] == "1"


def test_weak_or_reserved_sign_ins_are_refused(app):  # noqa: F811
    for name, password in (("bo", "123"), ("local-user", "example-pass-1"), ("", "example-pass-1")):
        sign_in(app, name, password)
        assert "Enter a name and a password" in notes(app)


def test_passwords_are_not_stored_as_text(tmp_path):
    repo = SqliteRepo(str(tmp_path / "a.db"))
    assert repo.sign_in("ada", "example-pass-1") == "created"
    assert b"example-pass-1" not in (tmp_path / "a.db").read_bytes()


def test_oversized_paste_is_refused(app):  # noqa: F811
    submit(app, "x = 1\n" * 5000)
    assert any("too long" in w.value for w in app.warning)
    assert not metrics(app)


@pytest.mark.parametrize("body", [
    "return open(PATH).read()",
    "import os; os.remove(PATH)",
    "import subprocess; return subprocess.run(['cmd', '/c', 'ver'])",
    "import socket; return socket.socket()",
    "import ctypes",
], ids=["read", "delete", "program", "network", "ctypes"])
def test_run_code_cannot_reach_outside_its_folder(tmp_path, body):
    secret = tmp_path / "secret.txt"
    secret.write_text("keep me")
    code = f"PATH = {str(secret)!r}\ndef f():\n    {body}\n"
    [run] = run_calls(code, [{"function": "f", "args": [], "expected": 0}])
    assert "PermissionError" in run["got"]
    assert secret.read_text() == "keep me"


def test_only_unusual_inputs_failing_is_not_called_a_bug():
    def run(ok, typical):
        return {"ok": ok, "typical": typical}

    assert verdict([run(False, True)], False) == "bug"
    assert verdict([run(True, True), run(False, False)], True) == "edge"
    assert verdict([run(True, True)], True) == "doubtful"
    assert verdict([], True) == "unproven"
    assert verdict([run(True, True)], False) == "clean"


@pytest.mark.parametrize("code, rules", [
    ("i = 0\nwhile i < 5:\n    print(i)\n", ["CM001"]),
    ("n = 3\nwhile n > 0:\n    n -= 1\n", []),
    ("q = [1]\nwhile q:\n    q.pop()\n", []),
    ("a = [1]\nfor i in range(len(a) + 1):\n    print(a[i])\n", ["CM002"]),
    ("a = [1]\nfor i in range(len(a) + 1):\n    print(i)\n", []),
    ("age = 5\nprint('age ' + age)\n", ["CM003"]),
    ("age = 5\nage = str(age)\nprint('age ' + age)\n", []),
    ("print(1 / 0)\n", ["CM004"]),
    ("def add(a, b):\n    a + b\n", ["CM005"]),
    ("x = [1, 2\ny = 3\n", ["syntax"]),
], ids=["endless", "countdown", "queue", "past-end", "index-only", "text-number",
        "converted", "zero", "thrown-away", "one-bracket-one-mistake"])
def test_beginner_checks(code, rules):
    assert [i["type"] for i in analyze_code(code)["issues"]] == rules
