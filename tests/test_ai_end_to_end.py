"""
End-to-end integration tests for CodeMentor AI.

Tests static analysis, finding conversion, AI feedback,
fallback feedback, database tracking, and progressive hints.
"""

import json
from unittest.mock import patch

import httpx

from ai.code_mentor_pipeline import analyze_code
from ai.fallback_feedback import generate_fallback_feedback
from ai.submission_service import (
    process_submission,
    request_session_hint,
)
from database.repo_sqlite import SqliteRepo
from database.tracker import MistakeTracker


def assert_raises(expected_exception, function, *args):
    """Verify that a function raises the expected exception."""

    try:
        function(*args)
    except expected_exception:
        return

    raise AssertionError(f"Expected {expected_exception.__name__}")


# Initialize an isolated, in-memory database.
repo = SqliteRepo()
tracker = MistakeTracker(repo)

user_id = "integration_student"
session_id = tracker.start_session(user_id, "AI Integration Test")


# Test 1: Duplicate diagnostics and reordered Gemini feedback.

code = "print(score)\nprint(score)\nprint(total)"

mock_feedback = {
    "feedback": [
        {
            "rule": "F821",
            "symbol": "total",
            "explanation": "The variable total is undefined.",
            "hints": {
                "1": "Check the variable names.",
                "2": "Check whether total was defined.",
                "3": "Define total before referencing it.",
            },
        },
        {
            "rule": "F821",
            "symbol": "score",
            "explanation": "The variable score is undefined.",
            "hints": {
                "1": "Review the names in your code.",
                "2": "Check whether score was defined.",
                "3": "Define score before referencing it.",
            },
        },
    ]
}

with patch(
    "ai.llm_feedback.request_gemini",
    return_value=json.dumps(mock_feedback),
) as mock_request:
    result1 = process_submission(user_id, session_id, code, tracker)

    mock_request.assert_called_once()

assert len(result1["analysis"]["issues"]) == 3
assert len(result1["submission"].new) == 2
assert len(result1["feedback"]["feedback"]) == 2
assert len(result1["feedback_by_issue"]) == 2

issue_ids = {}

for issue_id, feedback in result1["feedback_by_issue"].items():
    issue_ids[feedback["symbol"]] = issue_id

score_id = issue_ids["score"]
total_id = issue_ids["total"]

# Verify matching is based on rule and symbol, not response order.
for finding in result1["findings"]:
    stored = repo.find_issue(session_id, finding.fingerprint)

    matched_feedback = result1["feedback_by_issue"][stored["id"]]

    assert matched_feedback["rule"] == finding.rule_key
    assert matched_feedback["symbol"] == finding.symbol

assert (
    result1["feedback_by_issue"][score_id]["explanation"]
    == "The variable score is undefined."
)

assert (
    result1["feedback_by_issue"][total_id]["explanation"]
    == "The variable total is undefined."
)

print("Test 1 passed: Deduplication and feedback matching")


# Test 2: Progressive hints are associated with the correct issue.

score_feedback = result1["feedback_by_issue"][score_id]

for level in (1, 2, 3):
    hint = request_session_hint(
        tracker,
        user_id,
        session_id,
        score_id,
        result1,
    )

    assert hint == score_feedback["hints"][str(level)]

# Verify the maximum hint level.
hint = request_session_hint(
    tracker,
    user_id,
    session_id,
    score_id,
    result1,
)

assert hint == score_feedback["hints"]["3"]

# Verify that total has its own independent hint level.
hint = request_session_hint(
    tracker,
    user_id,
    session_id,
    total_id,
    result1,
)

assert hint == result1["feedback_by_issue"][total_id]["hints"]["1"]

print("Test 2 passed: Independent progressive hints")


# Test 3: Reject unauthorized hint requests.

assert_raises(
    PermissionError,
    request_session_hint,
    tracker,
    "unauthorized_student",
    session_id,
    score_id,
    result1,
)

assert_raises(
    ValueError,
    request_session_hint,
    tracker,
    user_id,
    session_id,
    "nonexistent_issue",
    result1,
)

print("Test 3 passed: Session and issue verification")


# Test 4: Repeated and resolved mistakes after resubmission.

corrected_code = "score = 95\nprint(score)\nprint(total)"

remaining_analysis = analyze_code(corrected_code)
remaining_feedback = generate_fallback_feedback(remaining_analysis)

with patch(
    "ai.llm_feedback.request_gemini",
    return_value=json.dumps(remaining_feedback),
):
    result2 = process_submission(
        user_id,
        session_id,
        corrected_code,
        tracker,
    )

assert result2["submission"].attempt_no == 2
assert result2["submission"].new == []
assert result2["submission"].repeated == [total_id]
assert result2["submission"].resolved == [score_id]

assert score_id not in result2["feedback_by_issue"]
assert total_id in result2["feedback_by_issue"]

# The remaining mistake should retain its previous hint level.
hint = request_session_hint(
    tracker,
    user_id,
    session_id,
    total_id,
    result2,
)

assert hint == result2["feedback_by_issue"][total_id]["hints"]["2"]

# A resolved mistake must not receive additional hints.
assert_raises(
    ValueError,
    request_session_hint,
    tracker,
    user_id,
    session_id,
    score_id,
    result2,
)

print("Test 4 passed: Resubmission and hint persistence")


# Test 5: Correct code skips Gemini entirely.

correct_code = "score = 95\ntotal = 100\nprint(score, total)"

with patch("ai.llm_feedback.request_gemini") as mock_request:
    result3 = process_submission(
        user_id,
        session_id,
        correct_code,
        tracker,
    )

    mock_request.assert_not_called()

assert result3["analysis"]["issues"] == []
assert result3["feedback"] == {"feedback": []}
assert result3["feedback_by_issue"] == {}
assert result3["submission"].resolved == [total_id]

print("Test 5 passed: Correct code skips Gemini")


# Test 6: Network failure triggers fallback feedback.

failure_code = "print(balance)"

with patch(
    "ai.llm_feedback.request_gemini",
    side_effect=httpx.ConnectError("Simulated network failure"),
):
    result4 = process_submission(
        user_id,
        session_id,
        failure_code,
        tracker,
    )

expected_fallback = generate_fallback_feedback(result4["analysis"])

assert result4["feedback"] == expected_fallback
assert len(result4["submission"].new) == 1

balance_id = result4["submission"].new[0]

assert result4["feedback_by_issue"][balance_id]["symbol"] == "balance"

print("Test 6 passed: Network failure fallback")


# Test 7: Incorrect Gemini symbol triggers per-issue fallback.

symbol_code = "print(amount)"

incorrect_feedback = generate_fallback_feedback(analyze_code(symbol_code))

incorrect_feedback["feedback"][0]["symbol"] = "wrong_variable"

with patch(
    "ai.llm_feedback.request_gemini",
    return_value=json.dumps(incorrect_feedback),
):
    result5 = process_submission(
        user_id,
        session_id,
        symbol_code,
        tracker,
    )

amount_id = result5["submission"].new[0]

assert result5["feedback_by_issue"][amount_id]["symbol"] == "amount"

assert result5["feedback"] == generate_fallback_feedback(result5["analysis"])

print("Test 7 passed: Incorrect feedback symbol handled")


# Test 8: AST and Ruff syntax diagnostic deduplication.

syntax_code = "if True\n    print('hello')"

with patch(
    "ai.llm_feedback.request_gemini",
    side_effect=httpx.ConnectError("Simulated network failure"),
):
    result6 = process_submission(
        user_id,
        session_id,
        syntax_code,
        tracker,
    )

assert any(issue["source"] == "AST" for issue in result6["analysis"]["issues"])

unique_fingerprints = {finding.fingerprint for finding in result6["findings"]}

assert len(result6["feedback_by_issue"]) == len(unique_fingerprints)

assert len(result6["feedback"]["feedback"]) == len(unique_fingerprints)

print("Test 8 passed: Syntax feedback and tracking consistency")


repo.db.close()

print("\nAll end-to-end integration tests passed")
