"""Drives the Streamlit page headlessly: review, hints, resubmit. No Gemini call."""
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import ai.llm_feedback

APP = str(Path(__file__).resolve().parent.parent / "app" / "main.py")
BAD = "import os\nx = 10\nprint(unknown_variable)\n"
PARTLY_FIXED = "x = 10\nprint(unknown_variable)\n"


@pytest.fixture
def app(tmp_path, monkeypatch):
    def no_key(prompt):
        raise KeyError("GEMINI_API_KEY")  # forces the built-in fallback feedback

    monkeypatch.setattr(ai.llm_feedback, "request_gemini", no_key)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("CODEMENTOR_DB", str(tmp_path / "test.db"))
    st.cache_resource.clear()
    return AppTest.from_file(APP, default_timeout=60).run()


def click(at, label, index=0):
    [b for b in at.button if b.label == label][index].click().run()
    assert not at.exception, at.exception


def submit(at, code):
    at.text_area[0].set_value(code).run()
    click(at, "Review Code")


def resubmit(at, code):
    at.text_area[1].set_value(code).run()
    click(at, "Resubmit Corrected Code")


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
    hints = [i.value for i in app.info]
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
    assert len(app.info) == 1


def test_clean_code_and_syntax_error(app):
    submit(app, "print('hi')\n")
    assert [s.value for s in app.success]
    submit(app, "def add(a, b:\n    return a + b\n")
    assert any("was never closed" in e.value for e in app.error)
    assert any("missing its closing partner" in m.value for m in app.markdown)
