"""
Tests for submission processing, mistake tracking,
and progressive hint persistence.
"""

from unittest.mock import patch

from ai.fallback_feedback import generate_fallback_feedback
from ai.submission_service import process_submission, request_hint
from database.repo_sqlite import SqliteRepo
from database.tracker import MistakeTracker


def mock_generate_feedback(user_code, analysis):
    return generate_fallback_feedback(analysis)


with patch(
    "ai.submission_service.generate_feedback",
    side_effect=mock_generate_feedback,
):
    # Initialize the database and tracker.
    repo = SqliteRepo()
    tracker = MistakeTracker(repo)

    user_id = "test_student"
    session_id = tracker.start_session(user_id, "Python Debugging Test")

    # Test 1: A new mistake.
    code1 = "print(score)"

    result1 = process_submission(user_id, session_id, code1, tracker)

    submission1 = result1["submission"]

    assert submission1.attempt_no == 1
    assert len(submission1.new) == 1
    assert len(submission1.repeated) == 0
    assert len(submission1.resolved) == 0

    issue_id = submission1.new[0]

    assert issue_id in result1["feedback_by_issue"]

    print("Test 1 passed: New mistake detected")

    # Test 2: A repeated mistake.
    result2 = process_submission(user_id, session_id, code1, tracker)

    submission2 = result2["submission"]

    assert submission2.attempt_no == 2
    assert len(submission2.new) == 0
    assert len(submission2.repeated) == 1
    assert len(submission2.resolved) == 0
    assert submission2.repeated[0] == issue_id

    print("Test 2 passed: Repeated mistake detected")

    # Test 3: A resolved mistake.
    code3 = "score = 95\nprint(score)"

    result3 = process_submission(user_id, session_id, code3, tracker)

    submission3 = result3["submission"]

    assert submission3.attempt_no == 3
    assert len(submission3.new) == 0
    assert len(submission3.repeated) == 0
    assert len(submission3.resolved) == 1
    assert submission3.resolved[0] == issue_id

    assert result3["feedback"] == {"feedback": []}
    assert result3["feedback_by_issue"] == {}

    stored_issue = repo.find_issue(session_id, result1["findings"][0].fingerprint)

    assert stored_issue["status"] == "resolved"
    assert stored_issue["attempts_seen"] == 2

    print("Test 3 passed: Resolved mistake detected")

    # Test 4: Progressive hint persistence.
    hint_repo = SqliteRepo()
    hint_tracker = MistakeTracker(hint_repo)

    hint_user = "hint_test_user"

    hint_session = hint_tracker.start_session(hint_user, "Hint Progression Test")

    hint_result = process_submission(
        hint_user,
        hint_session,
        "print(score)",
        hint_tracker,
    )

    hint_issue_id = hint_result["submission"].new[0]

    mock_feedback = {
        "rule": "F821",
        "symbol": "score",
        "explanation": "The variable score has not been defined.",
        "hints": {
            "1": "Check whether score exists.",
            "2": "Look for where score should be defined.",
            "3": "Find the print statement and define score before using it.",
        },
    }

    stored_hint_issue = hint_repo.find_issue(
        hint_session,
        hint_result["findings"][0].fingerprint,
    )

    assert stored_hint_issue["hint_level"] == 0

    assert (
        request_hint(hint_tracker, hint_issue_id, mock_feedback)
        == mock_feedback["hints"]["1"]
    )

    assert (
        request_hint(hint_tracker, hint_issue_id, mock_feedback)
        == mock_feedback["hints"]["2"]
    )

    assert (
        request_hint(hint_tracker, hint_issue_id, mock_feedback)
        == mock_feedback["hints"]["3"]
    )

    # Verify that the hint level cannot exceed 3.
    assert (
        request_hint(hint_tracker, hint_issue_id, mock_feedback)
        == mock_feedback["hints"]["3"]
    )

    stored_hint_issue = hint_repo.find_issue(
        hint_session,
        hint_result["findings"][0].fingerprint,
    )

    assert stored_hint_issue["hint_level"] == 3

    print("Test 4 passed: Progressive hints persist correctly")

    repo.db.close()
    hint_repo.db.close()


print("All submission service tests passed")
