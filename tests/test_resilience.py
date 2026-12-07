"""Bad-connection and bad-luck cases: nothing hangs, crashes or double counts."""
import json
import sqlite3

import httpx
import pytest

import ai.llm_feedback
import ai.submission_service
from app import practice
from tests.test_app import app, click, hint_texts, metrics, submit  # noqa: F401  (fixture)
from tests.test_exercises import GOOD

CODE = "print(totl)\n"
AI_REPLY = json.dumps({"feedback": [{
    "rule": "F821", "symbol": "totl", "explanation": "AI says: totl is not defined.",
    "hints": {"1": "a", "2": "b", "3": "c"}}]})


def test_gemini_calls_have_a_timeout(monkeypatch):
    seen = {}

    class FakeClient:
        def __init__(self, **kwargs):
            seen.update(kwargs)
            raise httpx.ReadTimeout("stalled")

    monkeypatch.setattr(ai.llm_feedback.genai, "Client", FakeClient)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    analysis = {"issues": [{"type": "F821", "message": "Undefined name `totl`", "line": 1}]}
    feedback = ai.llm_feedback.generate_feedback(CODE, analysis)
    assert seen["http_options"]["timeout"] == 45000
    assert feedback["feedback"]  # built-in feedback instead of an endless wait


def test_same_code_reviewed_twice_is_counted_once(app):  # noqa: F811
    submit(app, CODE)
    click(app, "Resubmit Corrected Code")  # the same code again
    assert metrics(app)["Mistakes tracked"] == "1"
    submit(app, "print(other)\n")  # different code is a new session
    assert metrics(app)["Mistakes tracked"] == "2"


def test_stale_hint_button_does_not_crash(app, tmp_path):  # noqa: F811
    submit(app, CODE)
    db = sqlite3.connect(tmp_path / "test.db")
    db.execute("update issues set status='resolved'")
    db.commit()
    click(app, "Get a hint")  # click() asserts there is no exception
    assert any("no longer open" in w.value for w in app.warning)
    assert not hint_texts(app)


def test_server_error_shows_a_message_and_retry_works(app, monkeypatch):  # noqa: F811
    real = ai.submission_service.analyze_code

    def explode(code):
        raise RuntimeError("analyzer blew up")

    monkeypatch.setattr(ai.submission_service, "analyze_code", explode)
    submit(app, CODE)
    assert any("Something went wrong" in e.value for e in app.error)
    monkeypatch.setattr(ai.submission_service, "analyze_code", real)
    click(app, "Review Code")
    assert metrics(app)["Mistakes tracked"] == "1"


def test_ai_outage_is_announced_and_can_be_retried(app, monkeypatch):  # noqa: F811
    state = {"up": False}

    def provider(prompt):
        if not state["up"]:
            raise OSError("network unreachable")
        return AI_REPLY

    monkeypatch.setattr(ai.llm_feedback, "request_gemini", provider)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    submit(app, CODE)
    assert any("AI tutor did not answer" in w.value for w in app.warning)
    state["up"] = True
    click(app, "Retry AI feedback")
    assert any(m.value.startswith("AI says") for m in app.markdown)
    assert not any("AI tutor" in w.value for w in app.warning)
    assert metrics(app)["Mistakes tracked"] == "1"  # retrying recorded nothing new


@pytest.mark.parametrize("error, calls", [(httpx.ConnectError("switched network"), 3),
                                          (httpx.ReadTimeout("slow"), 1)])
def test_practice_retries_drops_but_not_timeouts(monkeypatch, error, calls):
    made = []

    def provider(prompt):
        made.append(prompt)
        raise error

    monkeypatch.setattr(practice, "request_gemini", provider)
    monkeypatch.setattr(practice.time, "sleep", lambda seconds: None)
    with pytest.raises(type(error)):
        practice.ask_gemini("x")
    assert len(made) == calls


def test_endless_loop_answer_is_explained(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(practice, "request_gemini", lambda prompt: json.dumps(GOOD))
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    app.run()
    click(app, "New exercise")
    app.text_area[-1].set_value("def last_item(xs):\n    while True:\n        pass\n").run()
    click(app, "Check my solution")
    assert any("never ends" in e.value for e in app.error)
