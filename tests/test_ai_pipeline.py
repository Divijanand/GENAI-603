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


def test_one_unused_import_is_one_finding():
    # Ruff 0.17 also reports unsorted imports by default; we do not want that.
    issues = analyze_code("import os\nprint('hi')\n")["issues"]
    assert [i["type"] for i in issues] == ["F401"]


def test_extra_ruff_rule_families_are_off():
    code = "import sys\nimport os\nx = [1, 2]\nprint(sys.argv, os.name, x)\n"
    assert analyze_code(code)["issues"] == []  # not even an import-sorting note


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
