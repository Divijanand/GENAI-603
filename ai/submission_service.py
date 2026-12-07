"""
Filename: submission_service.py
Author: Ayra Babar
Date: 2026-11-30
Version: 2.0

Description:
    Coordinates static analysis, finding conversion, mistake tracking,
    AI feedback generation, and progressive hint requests for student
    code submissions.
"""

from ai.code_mentor_pipeline import analyze_code
from ai.fallback_feedback import generate_fallback_feedback
from ai.finding_adapter import convert_to_findings
from ai.llm_feedback import generate_feedback
from ai.progressive_hints import select_hint


# Explaining hundreds of problems at once helps nobody and makes a huge, costly prompt.
MAX_EXPLAINED = 8


def process_submission(user_id, session_id, user_code, tracker, extra=()):
    """
    Analyze submitted Python code, track mistakes, and generate feedback.

    Args:
        user_id (str): The student submitting code.
        session_id (str): The student's existing coding session.
        user_code (str): The submitted Python code.
        tracker (MistakeTracker): The tracker instance to use.
        extra (list): Findings from elsewhere (a logic bug still present) to
            record with this attempt. They get no feedback here.

    Returns:
        dict: Analysis results, findings, submission outcome,
              and feedback associated with tracked mistakes.
    """

    # Analyze code and record findings in the database.
    user_code = user_code.encode("utf-8", "replace").decode("utf-8")
    history = tracker.llm_context(user_id) if tracker.top_mistakes(user_id, 1) else ""
    analysis = analyze_code(user_code)
    findings = convert_to_findings(analysis)
    result = tracker.submit_attempt(session_id, user_id, user_code, [*findings, *extra])

    # Map fingerprints to original diagnostic dictionaries.
    unique = {}

    for issue in analysis["issues"]:
        for finding in convert_to_findings({"issues": [issue]}):
            if finding.fingerprint not in unique:
                unique[finding.fingerprint] = issue

    # Keep one Finding object per tracked fingerprint.
    selected = {}

    for finding in findings:
        if finding.fingerprint not in selected:
            selected[finding.fingerprint] = finding

    # Keep only diagnostics represented by tracked findings.
    filtered_issues = []

    for fingerprint in selected:
        filtered_issues.append(unique[fingerprint])

    filtered = {"issues": filtered_issues[:MAX_EXPLAINED], "history": history}

    # Generate feedback only when detected issues exist.
    if selected:
        feedback = generate_feedback(user_code, filtered)
    else:
        feedback = {"feedback": []}

    # Match generated feedback to database issue IDs.
    entries = {}

    for fp, finding in selected.items():
        matches = []

        for item in feedback["feedback"]:
            if item["rule"] == finding.rule_key and item["symbol"] == finding.symbol:
                matches.append(item)

        # Use fallback feedback if the match is missing or ambiguous.
        if len(matches) == 1:
            entry = matches[0]
        else:
            fallback = generate_fallback_feedback({"issues": [unique[fp]]})
            entry = fallback["feedback"][0]

        # Retrieve the stored mistake from the database.
        stored = tracker.repo.find_issue(session_id, fp)

        # Associate the feedback with its database issue ID.
        entries[stored["id"]] = entry

    return {
        "analysis": analysis,
        "findings": findings,
        "submission": result,
        "feedback": {"feedback": list(entries.values())},
        "feedback_by_issue": entries,
        "explained": filtered,
        "ai_unavailable": bool(selected) and feedback == generate_fallback_feedback(filtered),
    }


def refresh_feedback(user_code, submission_details):
    """
    Ask for AI feedback again without recording another attempt.

    Args:
        user_code (str): The code that was submitted.
        submission_details (dict): Result of process_submission(), updated in place.

    Returns:
        bool: True if AI feedback arrived this time.
    """

    explained = submission_details["explained"]
    feedback = generate_feedback(user_code, explained)

    if feedback == generate_fallback_feedback(explained):
        return False

    fresh = {(item["rule"], item["symbol"]): item for item in feedback["feedback"]}
    entries = submission_details["feedback_by_issue"]

    for issue_id, old in entries.items():
        entries[issue_id] = fresh.get((old["rule"], old["symbol"]), old)

    submission_details["feedback"] = {"feedback": list(entries.values())}
    submission_details["ai_unavailable"] = False

    return True


def request_hint(tracker, issue_id, feedback):
    """
    Advance the hint level for a tracked issue and return its hint.

    Args:
        tracker (MistakeTracker): Database mistake tracker.
        issue_id (str): ID of the mistake requesting help.
        feedback (dict): One validated feedback entry.

    Returns:
        str: The hint corresponding to the updated level.
    """

    level = tracker.next_hint_level(issue_id)
    return select_hint(feedback, level)


def request_session_hint(tracker, user_id, session_id, issue_id, submission_details):
    """
    Verify session ownership and issue status before returning a hint.

    Args:
        tracker (MistakeTracker): Database mistake tracker.
        user_id (str): The student requesting a hint.
        session_id (str): The student's coding session.
        issue_id (str): The tracked mistake requesting help.
        submission_details (dict): Current submission results.

    Returns:
        str: The next progressive hint.
    """

    # Verify that the session belongs to the requesting student.
    if tracker.repo.session_owner(session_id) != user_id:
        raise PermissionError("Session does not belong to user")

    # Retrieve the IDs of all open mistakes in the session.
    open_issue_ids = set()

    for row in tracker.repo.open_issues(session_id):
        open_issue_ids.add(row["id"])

    # Prevent hint requests for unrelated or resolved mistakes.
    if issue_id not in open_issue_ids:
        raise ValueError("Issue is not open in this session")

    # Retrieve the feedback associated with the requested mistake.
    feedback = submission_details["feedback_by_issue"][issue_id]

    return request_hint(tracker, issue_id, feedback)
