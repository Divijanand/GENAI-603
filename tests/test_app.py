"""Drives the Streamlit page headlessly: review, hints, resubmit, practice and
dashboard. No Gemini call."""
import json
from pathlib import Path

import pytest
import streamlit as st
from google.genai import errors
from streamlit.testing.v1 import AppTest

import ai.llm_feedback
from app import practice
from tests.test_exercises import BROKEN, GOOD

APP = str(Path(__file__).resolve().parent.parent / "app" / "main.py")
BAD = "import os\nx = 10\nprint(unknown_variable)\n"
PARTLY_FIXED = "x = 10\nprint(unknown_variable)\n"


@pytest.fixture
def app(tmp_path, monkeypatch):
    def no_key(prompt):
        raise KeyError("GEMINI_API_KEY")  # forces the built-in fallback feedback

    monkeypatch.setattr(ai.llm_feedback, "request_gemini", no_key)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("SUPABASE_URL", "")  # tests never touch the real project
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")
    monkeypatch.setenv("INVITE_CODE", "")
    monkeypatch.setenv("CODEMENTOR_DB", str(tmp_path / "test.db"))
    st.cache_resource.clear()
    return AppTest.from_file(APP, default_timeout=60).run()


def click(at, label, index=0):
    [b for b in at.button if b.label == label][index].click().run()
    assert not at.exception, at.exception


def submit(at, code):
    """Review a new program."""
    if any(b.label == "Start new review" for b in at.button):
        click(at, "Start new review")
    at.text_area[0].set_value(code).run()
    click(at, "Review Code")


def resubmit(at, code):
    at.text_area[0].set_value(code).run()
    click(at, "Resubmit Corrected Code")


def hint_texts(at):
    return [i.value for i in at.info if i.value.startswith("Hint ")]


def captions(at):
    return [c.value for c in at.caption]


def test_review_lists_and_tracks_mistakes(app):
    submit(app, BAD)
    errors = [e.value for e in app.error]
    assert any("unknown_variable" in e for e in errors)
    assert any("`os` imported but unused" in e for e in errors)
    assert any(c.startswith(f"Attempt 1: {len(errors)} new") for c in captions(app))


def test_hints_escalate_and_stop_at_three(app):
    submit(app, "print(unknown_variable)\n")
    click(app, "Get a hint")
    click(app, "Get another hint")
    click(app, "Get another hint")
    hints = hint_texts(app)
    assert [h.split(":")[0] for h in hints] == ["Hint 1", "Hint 2", "Hint 3"]
    assert len(set(hints)) == 3
    assert not [b for b in app.button if "hint" in b.label]


def test_resubmit_does_not_recount_and_old_buttons_go_away(app):
    submit(app, BAD)
    first = len(app.error)
    resubmit(app, PARTLY_FIXED)
    assert any(f"Attempt 2: 0 new, 1 seen before, {first - 1} fixed." == c
               for c in captions(app))
    # Only the latest review (one open mistake) offers a hint.
    assert len([b for b in app.button if "hint" in b.label]) == 1
    click(app, "Get a hint")
    assert len(hint_texts(app)) == 1


def test_clean_review_offers_a_fresh_start(app):
    submit(app, "print('hi')\n")
    # nothing to fix, so nothing to resubmit
    assert not [b for b in app.button if b.label == "Resubmit Corrected Code"]
    click(app, "Start new review")
    assert app.text_area[0].value == ""
    assert not app.success


def test_fixing_everything_ends_the_resubmit_step(app):
    submit(app, "print(unknown_variable)\n")
    assert not [b for b in app.button if b.label == "Review Code"]
    resubmit(app, "print('fixed')\n")
    assert not [b for b in app.button if b.label == "Resubmit Corrected Code"]
    assert [s.value for s in app.success]
    assert [b for b in app.button if b.label == "Start new review"]


def test_clean_code_and_syntax_error(app):
    submit(app, "print('hi')\n")
    assert [s.value for s in app.success]
    submit(app, "def add(a, b:\n    return a + b\n")
    assert any("was never closed" in e.value for e in app.error)
    assert any("missing its closing partner" in m.value for m in app.markdown)


def metrics(at):
    return {m.label: m.value for m in at.metric}


def test_dashboard_counts_each_mistake_once(app):
    assert not app.metric
    submit(app, BAD)
    total = len(app.error)
    assert metrics(app)["Mistakes tracked"] == str(total)
    resubmit(app, PARTLY_FIXED)
    assert metrics(app)["Mistakes tracked"] == str(total)
    assert metrics(app)["Fixed"] == f"{(total - 1) / total:.0%}"


def test_practice_needs_a_key(app):
    [button] = [b for b in app.button if b.label == "New exercise"]
    assert button.disabled
    assert any("GEMINI_API_KEY" in i.value for i in app.info)


def test_practice_generates_and_checks_an_exercise(app, monkeypatch):
    prompts = []

    def fake_gemini(prompt):
        prompts.append(prompt)
        return json.dumps(GOOD)

    monkeypatch.setattr(practice, "request_gemini", fake_gemini)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app.run()
    assert not prompts  # opening the page never calls the model
    click(app, "New exercise")
    assert len(prompts) == 1
    assert any(m.value == GOOD["prompt"] for m in app.markdown)

    app.text_area[-1].set_value(BROKEN["reference_solution"]).run()
    click(app, "Check my solution")
    assert any(e.value.startswith("0 of 2 tests passed") for e in app.error)
    # Half right: the friendly count says how close the student is.
    half = "def last_item(xs):\n    return xs[-1]\n"
    app.text_area[-1].set_value(half).run()
    click(app, "Check my solution")
    assert any(e.value.startswith("1 of 2 tests passed") for e in app.error)
    app.text_area[-1].set_value(GOOD["reference_solution"]).run()
    click(app, "Check my solution")
    assert any(s.value == "All 2 tests passed." for s in app.success)
    assert len(prompts) == 1  # checking an answer is free


def test_solution_that_cannot_run_gets_a_plain_message(app, monkeypatch):
    monkeypatch.setattr(practice, "request_gemini", lambda prompt: json.dumps(GOOD))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app.run()
    click(app, "New exercise")
    app.text_area[-1].set_value("def last_item(xs)\n    return xs[-1]\n").run()
    click(app, "Check my solution")
    assert any("could not run" in e.value for e in app.error)


def details(at):
    return [c.value for c in at.code if "Error" in c.value or "Exception" in c.value]


def test_practice_reports_an_unusable_reply_with_details(app, monkeypatch):
    monkeypatch.setattr(practice, "request_gemini", lambda prompt: None)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app.run()
    click(app, "New exercise")
    assert any("no exercise passed its own tests" in e.value for e in app.error)
    assert any("could not produce a verified exercise" in d for d in details(app))


def test_practice_shows_gemini_errors_without_the_key(app, monkeypatch):
    def refuse(prompt):
        raise errors.APIError(404, {"error": {"message": "model not found for key-123",
                                              "status": "NOT_FOUND"}})

    monkeypatch.setattr(practice, "request_gemini", refuse)
    monkeypatch.setenv("GEMINI_API_KEY", "key-123")
    app.run()
    click(app, "New exercise")
    assert any("Check your key and model access" in e.value for e in app.error)
    shown = " ".join(details(app))
    assert "NOT_FOUND" in shown and "key-123" not in shown


def test_busy_gemini_is_retried(app, monkeypatch):
    calls = []

    def flaky(prompt):
        calls.append(prompt)
        if len(calls) < 3:
            raise errors.APIError(503, {"error": {"message": "busy", "status": "UNAVAILABLE"}})
        return json.dumps(GOOD)

    monkeypatch.setattr(practice, "request_gemini", flaky)
    monkeypatch.setattr(practice.time, "sleep", lambda seconds: None)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app.run()
    click(app, "New exercise")
    assert len(calls) == 3
    assert any(m.value == GOOD["prompt"] for m in app.markdown)
