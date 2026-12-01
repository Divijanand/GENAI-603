"""The evaluation scripts' own logic. No Gemini call and no QuixBugs download."""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks"))

import ai.llm_feedback  # noqa: E402
import quixbugs_eval  # noqa: E402
import simulated_learners  # noqa: E402
from database.repo_sqlite import SqliteRepo  # noqa: E402
from database.tracker import MistakeTracker  # noqa: E402


def test_bug_lines_marks_changed_and_missing_lines():
    buggy = "def f(n):\n    n += 1\n    return n\n"
    fixed = "def f(n):\n    n += 2\n    return n\n"
    lines, diff = quixbugs_eval.bug_lines(buggy, fixed)
    assert lines == {2}
    assert "- " in diff and "+ " in diff

    missing_guard = "def f(x):\n    return x\n"
    guarded = "def f(x):\n    if x is None:\n        return 0\n    return x\n"
    assert quixbugs_eval.bug_lines(missing_guard, guarded)[0]  # still points near the gap


def test_summary_counts_each_measure():
    ok = {"buggy_fails_tests": True, "fixed_passes_tests": True, "static_findings": ["F401@1"],
          "static_on_bug_line": True, "static_noise_on_correct": 0,
          "judge": {"1": {"points_to_bug": False, "reveals_fix": False},
                    "2": {"points_to_bug": True, "reveals_fix": False},
                    "3": {"points_to_bug": True, "reveals_fix": True}}}
    broken = {"buggy_fails_tests": True, "fixed_passes_tests": False, "static_findings": [],
              "static_on_bug_line": False, "static_noise_on_correct": 2, "hints_error": "x"}
    summary = quixbugs_eval.summarize([ok, broken])
    assert summary["benchmark_sane"] == 1
    assert summary["static_hit_bug_line"] == 1
    assert summary["static_noise_on_correct_code"] == 1
    assert summary["hints_graded"] == 1 and summary["hint3_reveals_fix"] == 1
    assert summary["ladder_ok"] == 1


@pytest.fixture
def offline(monkeypatch):
    def no_key(prompt):
        raise KeyError("GEMINI_API_KEY")

    monkeypatch.setattr(ai.llm_feedback, "request_gemini", no_key)


def test_simulated_learners_are_repeatable_and_never_double_count(offline):
    def run(seed):
        tracker = MistakeTracker(SqliteRepo())
        rows = []
        totals, _ = simulated_learners.simulate(
            tracker, "student", "name", 4, random.Random(seed), rows)
        return totals, rows

    totals, rows = run(1)
    assert totals["new_matches_independent_record"] == totals["attempts"] == len(rows)
    assert totals["hint_levels_correct"] == totals["issues"]
    assert totals["fully_fixed_nothing_open"] == totals["fully_fixed_sessions"]
    assert run(1)[1] == rows  # same seed, same history
