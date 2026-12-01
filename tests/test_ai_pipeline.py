"""Analysis pipeline and feedback validation. No Gemini call is made."""
from copy import deepcopy

from ai.code_mentor_pipeline import analyze_code
from ai.fallback_feedback import generate_fallback_feedback
from ai.llm_feedback import validate_feedback

SAMPLE = """
import math
import os

print(unknown_variable)
"""


def sample():
    results = analyze_code(SAMPLE)
    return results, generate_fallback_feedback(results)


def test_static_analysis_reports_unused_imports_and_undefined_name():
    results, _ = sample()
    rules = [issue["type"] for issue in results["issues"]]
    assert rules.count("F401") == 2
    assert "F821" in rules


def test_well_formed_feedback_is_accepted():
    results, feedback = sample()
    assert validate_feedback(results, feedback)


def test_malformed_feedback_is_rejected():
    results, feedback = sample()

    missing_hints = deepcopy(feedback)
    missing_hints["feedback"][0].pop("hints")

    wrong_rule = deepcopy(feedback)
    wrong_rule["feedback"][0]["rule"] = "F999"

    duplicate = deepcopy(feedback)
    duplicate["feedback"].append(deepcopy(duplicate["feedback"][0]))

    empty_explanation = deepcopy(feedback)
    empty_explanation["feedback"][0]["explanation"] = ""

    for bad in (missing_hints, wrong_rule, duplicate, empty_explanation):
        assert not validate_feedback(results, bad)
