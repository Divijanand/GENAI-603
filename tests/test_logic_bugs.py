"""A logic bug the student agrees with is tracked, then proven fixed by running it."""
import json

from database.tracker import Finding, MistakeTracker
from tests.test_app import app, click, metrics, submit  # noqa: F401  (fixture)
from tests.test_logic_check import fake

WRONG = ("def factorial(n):\n    result = 1\n    for i in range(1, n):\n"
         "        result = result * i\n    return result\n")
RIGHT = WRONG.replace("range(1, n)", "range(1, n + 1)")
REPLY = json.dumps({"problem_found": True, "hints": ["nudge", "cause", "steps"],
                    "calls": [{"function": "factorial", "args": [4], "expected": 24}]})


def resubmit(at, code):
    at.text_area[0].set_value(code).run()
    click(at, "Resubmit Corrected Code")


def texts(elements):
    return " ".join(e.value for e in elements)


def labels(at):
    return [b.label for b in at.button]


def test_bug_is_saved_only_when_the_student_agrees_then_proven_fixed(app, monkeypatch):  # noqa: F811
    prompts = fake(monkeypatch, app, REPLY)
    submit(app, WRONG)
    click(app, "Check my logic")
    assert "Mistakes tracked" not in metrics(app) and "Resubmit Corrected Code" not in labels(app)
    click(app, "Yes, that is a bug: track it")
    assert metrics(app)["Mistakes tracked"] == "1"
    assert "Yes, that is a bug: track it" not in labels(app)

    resubmit(app, WRONG + "\n# no change that matters\n")
    assert "still there: factorial(4) should return 24. Your code gave 6." in texts(app.error)
    assert metrics(app)["Mistakes tracked"] == "1"  # same bug, not a new one
    assert "Resubmit Corrected Code" in labels(app)

    resubmit(app, "def factorial(n)\n    return 24\n")  # cannot run: not a fix
    assert "could not be run" in texts(app.error)

    resubmit(app, RIGHT)
    assert "Logic bug fixed" in texts(app.success)
    assert metrics(app)["Mistakes tracked"] == "2"  # the logic bug and the syntax slip
    assert metrics(app)["Fixed"] == "100%"
    assert "Resubmit Corrected Code" not in labels(app)
    assert len(prompts) == 1  # re-checking costs no AI call


def test_hints_count_towards_the_saved_bug(app, monkeypatch):  # noqa: F811
    fake(monkeypatch, app, REPLY)
    submit(app, WRONG)
    click(app, "Check my logic")
    click(app, "Show a logic hint")
    click(app, "Yes, that is a bug: track it")
    click(app, "Show the next logic hint")
    assert metrics(app)["Average hint level"] == "2.0 of 3"


def test_a_new_review_forgets_the_earlier_bug(app, monkeypatch):  # noqa: F811
    fake(monkeypatch, app, REPLY)
    submit(app, WRONG)
    click(app, "Check my logic")
    click(app, "Yes, that is a bug: track it")
    submit(app, "x = 1\nprint(x)\n")
    assert "still there" not in texts(app.error)
    assert "Resubmit Corrected Code" not in labels(app)


def test_add_finding_never_counts_a_mistake_twice():
    tracker = MistakeTracker()
    session = tracker.start_session("u")
    tracker.submit_attempt(session, "u", "x", [])
    bug = Finding("logic", "LOGIC", "m", "factorial")
    first = tracker.add_finding(session, "u", bug, 1)
    assert tracker.add_finding(session, "u", bug, 1) == first
    assert tracker.dashboard("u")["total_mistakes"] == 1
