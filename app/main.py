"""CodeMentor AI

Beginners paste Python here. ai/submission_service.py analyzes it with AST and
Ruff, records each mistake with the tracker (repeats are not counted as new
mistakes) and prepares an explanation and three progressive hints per mistake.
Without a GEMINI_API_KEY the service uses its built-in feedback. The Practice
and Dashboard tabs live in app/practice.py and app/dashboard.py.
From the project root:

    streamlit run app/main.py
"""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

# Streamlit puts app/ on the path, not the project root. Add the root so the
# ai/ and database/ packages import.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from ai.submission_service import process_submission, request_session_hint  # noqa: E402
from app.dashboard import show_dashboard  # noqa: E402
from app.practice import show_practice  # noqa: E402
from database.repo_sqlite import SqliteRepo  # noqa: E402
from database.tracker import MistakeTracker  # noqa: E402

USER_ID = "local-user"  # one local student until sign-in is added


def explain_syntax_error(error):
    """Say what the syntax error means in plain language."""
    message = (error.msg or "").lower()

    # The wording shifts between Python versions
    if "string" in message:
        return (
            "A string was started with a quote but never closed. "
            "Check that every opening quote has a matching closing quote."
        )
    if "unexpected eof" in message or "never closed" in message:
        return (
            "The code looks unfinished. A parenthesis, bracket, brace, or quote "
            "may be missing its closing partner."
        )
    if "indent" in message:
        return (
            "The indentation does not line up. Python uses spaces at the start of a line "
            "to group code, so lines in the same block should start at the same position."
        )
    if "expected ':'" in message or "expected an indented block" in message:
        return (
            "A line such as if, for, while, or def needs a colon at the end, "
            "and the following line should be indented."
        )
    if "unmatched" in message:
        return "A closing parenthesis, bracket, or brace does not have a matching opening one."

    return (
        "Python could not understand this line. Look for a typo, a missing colon, "
        "or a symbol that is in the wrong place."
    )


@st.cache_resource
def get_tracker(db_path):
    """One tracker per database file, kept across Streamlit reruns."""
    return MistakeTracker(SqliteRepo(db_path))


# Local history file (ignored by git). Tests point this somewhere temporary.
tracker = get_tracker(os.environ.get("CODEMENTOR_DB", str(ROOT / "codementor.db")))


def review(code):
    """Run one submission in the current session and keep what the page needs."""
    session_id = st.session_state.session_id
    with st.spinner("Reviewing your code..."):
        details = process_submission(USER_ID, session_id, code, tracker)

    lines = {(i["type"], i["message"]): i["line"] for i in details["analysis"]["issues"]}
    issues = {}
    for finding in details["findings"]:
        issue_id = tracker.repo.find_issue(session_id, finding.fingerprint)["id"]
        issues.setdefault(issue_id, {
            "category": finding.category,
            "rule": finding.rule_key,
            "message": finding.message,
            "line": lines.get((finding.rule_key, finding.message)),
        })
    return {"code": code, "details": details, "issues": issues}


def explanation_for(issue, entry):
    """The service's explanation, or Ahmad's plainer one for offline syntax errors."""
    if not os.environ.get("GEMINI_API_KEY") and issue["category"] in ("syntax", "indentation"):
        return explain_syntax_error(SimpleNamespace(msg=issue["message"]))
    return entry["explanation"]


def show_review(result, latest):
    """List each mistake. Hint buttons appear only on the latest submission."""
    details = result["details"]
    outcome = details["submission"]
    st.caption(
        f"Attempt {outcome.attempt_no}: {len(outcome.new)} new, "
        f"{len(outcome.repeated)} seen before, {len(outcome.resolved)} fixed."
    )
    if not result["issues"]:
        st.success("No issues found by the syntax and lint checks.")
        return

    for issue_id, issue in result["issues"].items():
        where = f"Line {issue['line']}" if issue["line"] else "Your code"
        tag = "new" if issue_id in outcome.new else "seen before"
        st.error(f"{where}: {issue['message']} ({issue['category']}, {issue['rule']}, {tag})")
        if not latest:
            continue

        st.write(explanation_for(issue, details["feedback_by_issue"][issue_id]))
        shown = st.session_state.hints.setdefault(issue_id, [])
        for number, text in enumerate(shown, start=1):
            st.info(f"Hint {number}: {text}")
        if len(shown) < 3 and st.button(
            "Get a hint" if not shown else "Get another hint",
            key=f"hint-{outcome.attempt_no}-{issue_id}",
        ):
            shown.append(request_session_hint(
                tracker, USER_ID, st.session_state.session_id, issue_id, details))
            st.rerun()


st.set_page_config(page_title="CodeMentor AI")
st.title("CodeMentor AI")
st.write(
    "CodeMentor AI helps beginner Python programmers review and debug their code. "
    "Paste a program in the box below, then click Review Code to submit it."
)

# Local variables vanish on the next click. Keep the reviews here or the
# first result disappears as soon as someone hits Resubmit
if "original_review" not in st.session_state:
    st.session_state.original_review = None
if "corrected_review" not in st.session_state:
    st.session_state.corrected_review = None

review_tab, practice_tab, dashboard_tab = st.tabs(["Review code", "Practice", "My mistakes"])

with review_tab:
    code = st.text_area(
        "Enter your Python code below:",
        height=300,
        placeholder="Paste your Python code here",
    )

    if st.button("Review Code"):
        if not code.strip():
            st.warning("Please enter some Python code before requesting a review.")
        else:
            # A new first submission starts a new debugging session.
            st.session_state.session_id = tracker.start_session(
                USER_ID, code.strip().splitlines()[0][:60])
            st.session_state.hints = {}
            st.session_state.original_review = review(code)
            # Old correction belonged to the previous submission.
            st.session_state.corrected_review = None

    if st.session_state.original_review is not None:
        original = st.session_state.original_review
        # Filled after the resubmit button runs, so it knows if it is still the latest.
        original_area = st.container()

        # Don't ask for a fix until we've actually reviewed something
        corrected_code = st.text_area(
            "Submit corrected code:",
            height=300,
            placeholder="Paste your corrected Python code here",
        )

        if st.button("Resubmit Corrected Code"):
            if not corrected_code.strip():
                st.warning("Please enter your corrected Python code before resubmitting.")
            else:
                # Same session, so a repeated mistake is not counted as a new one.
                st.session_state.corrected_review = review(corrected_code)

        corrected = st.session_state.corrected_review

        with original_area:
            st.subheader("Review")
            show_review(original, latest=corrected is None)
            st.caption("Submitted code:")
            st.code(original["code"], language="python")

        if corrected is not None:
            st.subheader("Review of corrected code")
            show_review(corrected, latest=True)
            st.caption("Corrected code:")
            st.code(corrected["code"], language="python")

# Drawn after the review so both tabs include what was just submitted.
with practice_tab:
    show_practice(tracker, USER_ID)

with dashboard_tab:
    show_dashboard(tracker, USER_ID)
