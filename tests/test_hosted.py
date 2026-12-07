"""A hosted demo: invite code, a ceiling on AI calls, and no shared guest history."""
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import ai.llm_feedback
from ai import ai_budget
from database.exercises import _env_without_secrets
from tests.test_app import APP, app, click, metrics, submit  # noqa: F401  (fixture)

CODE = "class-demo-603"


@pytest.fixture
def fresh_budget(monkeypatch):
    monkeypatch.setattr(ai_budget, "_today", {"day": None, "calls": 0})


def visitor():
    return AppTest.from_file(APP, default_timeout=60).run()


def enter(at, code):
    at.text_input[0].set_value(code)
    click(at, "Enter")


def test_nothing_is_shown_without_the_invite_code(app, monkeypatch):  # noqa: F811
    monkeypatch.setenv("INVITE_CODE", CODE)
    at = visitor()
    assert not at.text_area and not at.tabs
    enter(at, "wrong")
    assert any("not right" in e.value for e in at.error) and not at.text_area
    enter(at, f"  {CODE.upper()} ")
    assert at.text_area and at.tabs


def test_hosted_visitors_do_not_share_a_guest_history(app, monkeypatch):  # noqa: F811
    monkeypatch.setenv("INVITE_CODE", CODE)
    st.cache_resource.clear()
    first, second = visitor(), visitor()
    enter(first, CODE)
    submit(first, "print(missing)\n")
    assert metrics(first)["Mistakes tracked"] == "1"
    enter(second, CODE)
    assert "Mistakes tracked" not in metrics(second)


def fake_google(monkeypatch):
    calls = []

    class Client:
        def __init__(self, **settings):
            self.models = self

        def generate_content(self, **request):
            calls.append(request)
            return type("Reply", (), {"text": "{}"})()

    monkeypatch.setattr(ai.llm_feedback.genai, "Client", Client)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    return calls


@pytest.mark.parametrize("setting", ["AI_CALLS_PER_VISITOR", "AI_CALLS_PER_DAY"])
def test_calls_stop_at_the_limit(monkeypatch, fresh_budget, setting):
    calls = fake_google(monkeypatch)
    monkeypatch.setenv("INVITE_CODE", "")
    monkeypatch.setenv("AI_CALLS_PER_VISITOR", "")
    monkeypatch.setenv("AI_CALLS_PER_DAY", "")
    monkeypatch.setenv(setting, "2")
    monkeypatch.setattr(ai_budget.st, "session_state", {})
    ai.llm_feedback.request_gemini("a")
    ai.llm_feedback.request_gemini("b")
    with pytest.raises(ai_budget.AILimitReached):
        ai.llm_feedback.request_gemini("c")
    assert len(calls) == 2


def test_no_limit_on_your_own_computer(monkeypatch, fresh_budget):
    calls = fake_google(monkeypatch)
    for name in ("INVITE_CODE", "AI_CALLS_PER_VISITOR", "AI_CALLS_PER_DAY"):
        monkeypatch.setenv(name, "")
    for _ in range(250):
        ai.llm_feedback.request_gemini("a")
    assert len(calls) == 250


def test_page_says_when_the_limit_is_used_up(app, monkeypatch, fresh_budget):  # noqa: F811
    def limited(prompt):
        raise ai_budget.AILimitReached("This demo's AI limit is used up.")

    monkeypatch.setattr("app.practice.request_gemini", limited)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app.run()
    submit(app, "x = 1\nprint(x)\n")
    click(app, "Check my logic")
    assert any("limit is used up" in w.value for w in app.warning)
    click(app, "New exercise")
    assert sum("limit is used up" in w.value for w in app.warning) >= 1


def test_run_code_cannot_see_the_invite_code(monkeypatch):
    monkeypatch.setenv("INVITE_CODE", CODE)
    assert "INVITE_CODE" not in _env_without_secrets()
