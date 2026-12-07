"""The on-demand logic check: asked only on a click, hints one at a time."""
import json

import pytest

from app import logic_check, practice
from tests.test_app import app, click, metrics, submit  # noqa: F401  (fixture)

CLEAN = "def add(a, b):\n    return a - b\n"
BUG = json.dumps({"problem_found": True, "hints": ["nudge", "cause", "steps"]})


def fake(monkeypatch, app, reply):  # noqa: F811
    prompts = []

    def gemini(prompt):
        prompts.append(prompt)
        return reply

    monkeypatch.setattr(practice, "request_gemini", gemini)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app.run()
    return prompts


def logic_hints(at):
    return [i.value for i in at.info if i.value.startswith("Logic hint")]


def test_asks_only_on_click_and_reveals_hints_one_at_a_time(app, monkeypatch):  # noqa: F811
    prompts = fake(monkeypatch, app, BUG)
    submit(app, CLEAN)
    assert not prompts
    app.text_input(key="logic_goal").set_value("add two numbers").run()
    click(app, "Check my logic")
    assert len(prompts) == 1 and "add two numbers" in prompts[0] and "a - b" in prompts[0]
    assert not logic_hints(app)
    click(app, "Show a logic hint")
    click(app, "Show the next logic hint")
    click(app, "Show the next logic hint")
    assert logic_hints(app) == ["Logic hint 1: nudge", "Logic hint 2: cause",
                                "Logic hint 3: steps"]
    assert not [b for b in app.button if "logic" in b.label]
    assert len(prompts) == 1
    assert "Mistakes tracked" not in metrics(app)  # an AI opinion is not recorded


def test_no_problem_is_not_presented_as_a_guarantee(app, monkeypatch):  # noqa: F811
    fake(monkeypatch, app, json.dumps({"problem_found": False, "hints": []}))
    submit(app, CLEAN)
    click(app, "Check my logic")
    assert any("not a guarantee" in i.value for i in app.info)


def test_unusable_reply_can_be_retried(app, monkeypatch):  # noqa: F811
    fake(monkeypatch, app, "not json")
    submit(app, CLEAN)
    click(app, "Check my logic")
    assert any("could not check your logic" in e.value for e in app.error)
    assert [b for b in app.button if b.label == "Check my logic"]


def test_no_button_without_a_key_with_errors_or_for_long_code(app, monkeypatch):  # noqa: F811
    def labels():
        return [b.label for b in app.button]

    submit(app, CLEAN)
    assert "Check my logic" not in labels()
    fake(monkeypatch, app, BUG)
    submit(app, "print(missing)\n")
    assert "Check my logic" not in labels()
    submit(app, "x = 1\n" * 1000)
    assert "Check my logic" not in labels()


@pytest.mark.parametrize("reply", ['[]', '{"problem_found": "yes"}',
                                   '{"problem_found": true, "hints": ["only one"]}'])
def test_bad_shapes_are_rejected(reply):
    with pytest.raises(ValueError):
        logic_check.parse_reply(reply)
