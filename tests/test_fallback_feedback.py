from ai.fallback_feedback import generate_fallback_feedback
from ai.llm_feedback import validate_feedback

analysis_results = {
    "issues": [
        {
            "source": "Ruff",
            "type": "F821",
            "category": "name",
            "line": 1,
            "message": "Undefined name `score`",
        }
    ]
}

result = generate_fallback_feedback(analysis_results)

assert validate_feedback(analysis_results, result) is True
assert len(result["feedback"]) == 1
assert result["feedback"][0].get("rule") == "F821"
assert result["feedback"][0].get("symbol") == "score"
assert (
    result["feedback"][0].get("explanation")
    == "Python cannot find a definition for the name being used. Reported diagnostic on line 1: Undefined name `score`"
)
assert len(result["feedback"][0].get("hints")) == 3
assert set(result["feedback"][0]["hints"].keys()) == {"1", "2", "3"}


unknown_analysis = {
    "issues": [
        {
            "source": "Ruff",
            "type": "E711",
            "category": "style",
            "line": 4,
            "message": "Comparison to None should be `cond is None`",
        }
    ]
}

unknown_result = generate_fallback_feedback(unknown_analysis)

assert validate_feedback(unknown_analysis, unknown_result) is True
assert len(unknown_result["feedback"]) == 1
assert unknown_result["feedback"][0].get("rule") == "E711"
assert (
    unknown_result["feedback"][0].get("explanation")
    == "The static analyzer detected a potential problem in your code. Reported diagnostic on line 4: Comparison to None should be `cond is None`"
)
assert len(unknown_result["feedback"][0].get("hints")) == 3
assert set(unknown_result["feedback"][0]["hints"].keys()) == {"1", "2", "3"}


multiple_analysis = {
    "issues": [
        analysis_results["issues"][0],
        unknown_analysis["issues"][0],
    ]
}

multiple_result = generate_fallback_feedback(multiple_analysis)
assert validate_feedback(multiple_analysis, multiple_result) is True
assert len(multiple_result["feedback"]) == 2
assert multiple_result["feedback"][0].get("rule") == "F821"
assert multiple_result["feedback"][1].get("rule") == "E711"


empty_analysis = {"issues": []}

empty_result = generate_fallback_feedback(empty_analysis)
assert validate_feedback(empty_analysis, empty_result) is True
assert len(empty_result["feedback"]) == 0


first_result = generate_fallback_feedback(analysis_results)
second_result = generate_fallback_feedback(analysis_results)

original_hint = second_result["feedback"][0]["hints"]["1"]
first_result["feedback"][0]["hints"]["1"] = "Modified hint"
third_result = generate_fallback_feedback(analysis_results)

assert first_result["feedback"][0]["hints"]["1"] == "Modified hint"
assert second_result["feedback"][0]["hints"]["1"] == original_hint
assert third_result["feedback"][0]["hints"]["1"] == original_hint
