"""CodeMentor AI

Beginners paste Python here. ai/submission_service.py analyzes it with AST and
Ruff, records each mistake with the tracker (repeats are not counted as new
mistakes) and prepares an explanation and three progressive hints per mistake.
Without a GEMINI_API_KEY the service uses its built-in feedback. The Practice
and Dashboard tabs live in app/practice.py and app/dashboard.py.
From the project root:

    streamlit run app/main.py
"""

import logging
import os
import secrets
import sys
from pathlib import Path
from html import escape
from types import SimpleNamespace

# Streamlit puts app/ on the path, not the project root. Add the root so the
# ai/ and database/ packages import.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from ai import ai_budget  # noqa: E402
from ai.submission_service import (  # noqa: E402
    MAX_EXPLAINED,
    process_submission,
    refresh_feedback,
    request_session_hint,
)
from app import cloud, invite, panels, style  # noqa: E402
from app.dashboard import show_dashboard  # noqa: E402
from app.goal_preview import show_goal_preview  # noqa: E402
from app.logic_bugs import Tracking, recheck_all, show_checks  # noqa: E402
from app.logic_check import MAX_GOAL_CHARS, show_logic_check  # noqa: E402
from app.more_help import show_more_help  # noqa: E402
from app.practice import show_practice  # noqa: E402
from app.proof import proof  # noqa: E402
from database.repo_sqlite import SqliteRepo  # noqa: E402
from database.repo_supabase import SupabaseRepo  # noqa: E402
from database.tracker import MistakeTracker  # noqa: E402

MAX_CODE_CHARS = 20_000  # a beginner program; bigger pastes are slow and costly


GUEST = "local-user"  # shared history for anyone who has not signed in
MIN_PASSWORD = 6


def current_user():
    """Whose history is shown: the signed-in student, otherwise the guest."""
    if st.session_state.get("signed_in"):
        return st.session_state.signed_in
    if not os.environ.get("INVITE_CODE", "").strip():
        return GUEST
    # On a hosted demo, visitors must not share one guest history.
    return st.session_state.setdefault("guest_id", f"guest-{secrets.token_hex(8)}")


def _sign_in(create=False):
    cloud_on = cloud.configured()
    name = st.session_state.get("name", "").strip().lower()
    password = st.session_state.get("password", "")
    st.session_state.password = ""
    if not name or name == GUEST or len(password) < MIN_PASSWORD or (cloud_on and "@" not in name):
        what = "an email" if cloud_on else "a name"
        st.session_state.account_note = (
            f"Enter {what} and a password of at least {MIN_PASSWORD} characters.")
        return
    client = user_id = None
    if cloud_on:
        with st.spinner("Contacting the account service..."):
            client, user_id, problem = cloud.authenticate(name, password, create)
        if problem:
            st.session_state.account_note = problem
            return
        note = ""
    else:
        outcome = local_tracker.repo.sign_in(name, password)
        if outcome == "wrong":
            st.session_state.account_note = "That password does not match this name."
            return
        note = "New account created. Use this password next time." if outcome == "created" else ""
    _switch_student()
    st.session_state.signed_in = user_id or name
    st.session_state.display_name = name
    st.session_state.cloud_client = client
    st.session_state.account_note = note


def _sign_out():
    client = st.session_state.get("cloud_client")
    if client:
        try:
            client.auth.sign_out()
        except Exception:  # signing out locally is what matters
            logging.getLogger(__name__).warning("cloud sign-out failed", exc_info=True)
    _switch_student()
    st.session_state.signed_in = st.session_state.cloud_client = None
    st.session_state.account_note = ""


def show_account():
    """Sign in to keep a private history; works without it as a shared guest."""
    if st.session_state.get("signed_in"):
        with st.popover(st.session_state.display_name):
            st.caption(f"Signed in as {st.session_state.display_name}")
            st.button("Sign out", on_click=_sign_out)
    else:
        cloud_on = cloud.configured()
        # A form sends both boxes together with the click, or when Enter is pressed.
        with st.popover("Sign in"), st.form("account", border=False):
            st.text_input("Email" if cloud_on else "Name", max_chars=120, key="name")
            st.text_input("Password", type="password", max_chars=128, key="password")
            if cloud_on:
                st.form_submit_button("Sign in", on_click=_sign_in)
                st.form_submit_button("Create account", on_click=_sign_in, args=(True,))
            else:
                st.form_submit_button("Sign in or create", on_click=_sign_in)
    if st.session_state.get("account_note"):
        st.caption(st.session_state.account_note)


def _switch_student():
    """Never show one student's code, hints or exercise to the next."""
    _start_new_review()
    for key in ("session_id", "exercise", "exercise_result", "logic", "logic_goal"):
        st.session_state.pop(key, None)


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
local_tracker = get_tracker(os.environ.get("CODEMENTOR_DB", str(ROOT / "codementor.db")))
# A student signed in to Supabase keeps their history there instead.
tracker = (MistakeTracker(SupabaseRepo(st.session_state.cloud_client))
           if st.session_state.get("cloud_client") else local_tracker)


def history_panel(draw):
    """Draw something that reads history; an unreachable database must not break the page."""
    try:
        draw()
    except Exception:
        logging.getLogger(__name__).exception("history unavailable")
        st.warning("Your saved history cannot be reached right now. Try again shortly, "
                   "or sign out to continue as a guest.")


def review(code):
    """Run one submission in the current session and keep what the page needs."""
    session_id = st.session_state.session_id
    with st.spinner("Reviewing your code..."):
        checks, still_there = recheck_all(code)
        details = process_submission(current_user(), session_id, code, tracker, still_there)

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
    return {"code": code, "details": details, "issues": issues, "logic": checks,
            "open_logic_bug": bool(still_there)}


def safe_review(code):
    """review(), but a failure shows a message instead of a traceback. None if it failed."""
    try:
        return review(code)
    except Exception:  # whatever broke, keep the page and the student's code
        logging.getLogger(__name__).exception("review failed")
        st.error("Something went wrong while reviewing your code. Your code is still in "
                 "the box, so you can click the button again to retry.")
        return None


def offer_ai_retry(result):
    """Say when the explanations are the built-in ones, and let the student retry."""
    details = result["details"]
    if not (details.get("ai_unavailable") and os.environ.get("GEMINI_API_KEY")):
        return
    if ai_budget.exhausted():
        st.warning("This demo's AI limit is used up, so these are built-in explanations.")
        return
    st.warning("The AI tutor did not answer, so these are built-in explanations. Check your "
               "internet connection (some Wi-Fi networks need you to sign in first).")
    if st.button("Retry AI feedback", key=f"retry-{details['submission'].attempt_no}"):
        with st.spinner("Asking the AI tutor again..."):
            answered = refresh_feedback(result["code"], details)
        if answered:
            st.rerun()
        st.caption("Still no answer. You can try again in a moment.")


def explanation_for(issue, entry):
    """The service's explanation, or Ahmad's plainer one for offline syntax errors."""
    if not os.environ.get("GEMINI_API_KEY") and issue["category"] in ("syntax", "indentation"):
        return explain_syntax_error(SimpleNamespace(msg=issue["message"]))
    return entry["explanation"]


def show_review(result):
    """The latest submission: each mistake, its explanation and hints."""
    details = result["details"]
    outcome = details["submission"]
    st.caption(
        f"Attempt {outcome.attempt_no}: {len(outcome.new)} new, "
        f"{len(outcome.repeated)} seen before, {len(outcome.resolved)} fixed."
    )
    show_checks(result["logic"])
    if not result["issues"]:
        st.success("No issues found by the syntax and lint checks. "
                   "They cannot tell whether your code does what you meant.")
        show_logic_check(result["code"], Tracking(
            tracker, current_user(), st.session_state.session_id, result))
        return

    offer_ai_retry(result)
    # Say which part is checked by rules and which is written by a model.
    from_ai = os.environ.get("GEMINI_API_KEY") and not details.get("ai_unavailable")
    st.caption("Found by Python's parser and lint rules. Explanations and hints "
               + ("are written by the AI tutor." if from_ai else "are built in."))

    hidden = len(result["issues"]) - MAX_EXPLAINED
    if hidden > 0:
        st.info(f"Showing the first {MAX_EXPLAINED} problems. {hidden} more were recorded; "
                "fix these and resubmit to see the rest.")
    for issue_id, issue in list(result["issues"].items())[:MAX_EXPLAINED]:
        where = f"Line {issue['line']}" if issue["line"] else "Your code"
        tag = "new" if issue_id in outcome.new else "seen before"
        st.error(f"{where}: {issue['message']} ({issue['category']}, {issue['rule']}, {tag})")
        st.write(explanation_for(issue, details["feedback_by_issue"][issue_id]))
        shown = st.session_state.hints.setdefault(issue_id, [])
        for number, text in enumerate(shown, start=1):
            st.info(f"Hint {number}: {text}")
        if len(shown) < 3 and st.button(
            "Get a hint" if not shown else "Get another hint",
            key=f"hint-{outcome.attempt_no}-{issue_id}",
        ):
            try:
                shown.append(request_session_hint(
                    tracker, current_user(), st.session_state.session_id, issue_id, details))
            except (ValueError, PermissionError, KeyError):
                # e.g. an interrupted resubmit already marked this mistake as fixed
                st.warning("That mistake is no longer open. Resubmit your code to refresh the list.")
            else:
                st.rerun()
        if len(shown) >= 3:
            show_more_help(issue_id, issue["message"], shown)


st.set_page_config(page_title="CodeMentor AI", layout="wide")
style.apply()

EXAMPLE_CODE = """import os


def average(numbers):
    total = 0
    for n in numbers:
        total = total + n
    return total / len(number)


scores = [72, 88, 95]
print("Average:", average(scores))
"""

# Runs without any error and is still wrong: only running it shows that.
LOGIC_EXAMPLE = """def factorial(n):
    result = 1
    for i in range(1, n):
        result = result * i
    return result
"""

EDITOR_HEIGHT = 360
RESULT_HEIGHT = 590


def _page_head(title, subtitle):
    return f'<div class="cm-page-head"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>'


def _load(text):
    """Put an example, or nothing, in the editor and forget the last program."""
    _start_new_review()
    st.session_state.code_input = text
    st.session_state.logic_goal = ""  # a different program, so a different goal


def _start_new_review():
    """Clear the editor and the previous results so the next program starts fresh."""
    st.session_state.code_input = ""
    st.session_state.original_review = None
    st.session_state.corrected_review = None
    st.session_state.hints = {}
    st.session_state.extra_hints = {}
    st.session_state.session_code = None
    st.session_state.logic_bugs = {}
    st.session_state.pop("logic", None)


def scroll_to(key):
    """On a narrow screen the result is under the editor, so bring it into view."""
    st.session_state.scrolls = st.session_state.get("scrolls", 0) + 1
    # The number makes each script new, so the browser runs it again.
    st.html(f"<script>/* {st.session_state.scrolls} */ setTimeout(() => innerWidth <= 900 && "
            f"document.querySelector('.st-key-{key}')?.scrollIntoView({{behavior: 'smooth'}}), 150)"
            "</script>", unsafe_allow_javascript=True)


def needs_fix(result):
    return bool(result["issues"]) or result["open_logic_bug"]


def show_progress():
    stats = tracker.dashboard(current_user())
    total = stats["total_mistakes"]
    fixed = round(stats["resolve_rate"] * total)
    note = (f"<b>{fixed}</b> of <b>{total}</b> tracked mistakes fixed" if total
            else "Nothing tracked yet")
    st.html(f'<p class="cm-progress">{note}</p>')
    weak_spots.html(panels.weak_spots(stats["top"]))


def first_review(code):
    """A new program starts a new debugging session."""
    # The same code sent again (double click, or a click while the first one
    # was still waiting) must not count its mistakes twice.
    if code.strip() != st.session_state.get("session_code"):
        st.session_state.session_code = None
        try:
            st.session_state.session_id = tracker.start_session(
                current_user(), code.strip().splitlines()[0][:60])
            st.session_state.session_code = code.strip()
        except Exception:
            logging.getLogger(__name__).exception("could not start a session")
            st.session_state.session_id = None
        st.session_state.hints = {}
        st.session_state.extra_hints = {}
        st.session_state.logic_bugs = {}
        st.session_state.pop("logic", None)
        st.session_state.original_review = None
        st.session_state.corrected_review = None
    if st.session_state.get("session_id") is None:
        st.error("Your saved history cannot be reached. Try again shortly, or sign "
                 "out to continue as a guest.")
        return False
    if st.session_state.original_review is None:
        st.session_state.original_review = safe_review(code)
    return st.session_state.original_review is not None


def resubmit(code):
    """Same session, so a repeated mistake is not counted as a new one."""
    if code == (st.session_state.corrected_review or {}).get("code"):
        return False
    result = safe_review(code)
    if result is not None:
        st.session_state.corrected_review = result
    return result is not None


# Local variables vanish on the next click. Keep the reviews here or the
# first result disappears as soon as someone hits Resubmit
if "original_review" not in st.session_state:
    st.session_state.original_review = None
if "corrected_review" not in st.session_state:
    st.session_state.corrected_review = None

if not invite.admitted():
    invite.show_gate()
    st.stop()

style.topbar()

review_tab, practice_tab, dashboard_tab = st.tabs(["Review", "Practice", "My Mistakes"])

with review_tab:
    st.html(panels.PIPELINE)
    with st.container(key="workbench"):
        editor_col, result_col = st.columns([1.15, 1], gap="medium")
    weak_spots = st.empty()  # filled once this submission has been counted

with editor_col:
    # Always on the page, so the goal survives errors, hints and resubmits.
    st.text_input("What should your code do? (optional)", max_chars=MAX_GOAL_CHARS,
                  placeholder="e.g. find the largest number in a list", key="logic_goal")
    st.html(panels.FILE_BAR)
    code = st.text_area(
        "Your Python code",
        height=EDITOR_HEIGHT,
        placeholder="# paste or type your Python here",
        key="code_input",
        label_visibility="collapsed",
    )

    latest = st.session_state.corrected_review or st.session_state.original_review
    fixing = latest is not None and needs_fix(latest)
    with st.container(horizontal=True, key="editor_actions"):
        clicked = st.button("Resubmit Corrected Code" if fixing else "Review Code",
                            type="primary")
        if latest is not None:
            st.button("Start new review", on_click=_start_new_review)
        else:
            st.button("Load example", on_click=_load, args=(EXAMPLE_CODE,))
            st.button("Load logic bug", on_click=_load, args=(LOGIC_EXAMPLE,))
            st.button("Clear", on_click=_load, args=("",))

    if clicked:
        if not code.strip():
            st.warning("Please enter some Python code before requesting a review.")
        elif len(code) > MAX_CODE_CHARS:
            st.warning("That is too long for a review. Paste one program of up to "
                       f"{MAX_CODE_CHARS:,} characters.")
        elif (resubmit if fixing else first_review)(code):
            st.session_state.scroll_to = "result"
            st.rerun()  # redraw so the buttons match the new result

with result_col, st.container(height=RESULT_HEIGHT, border=False, key="result"):
    goal = st.session_state.get("logic_goal", "").strip()
    if latest is None and show_goal_preview(goal, auto=True):
        pass  # the student's own goal replaces the sample
    elif latest is None:
        st.html('<p class="cm-note">Some code runs without any error and is still wrong. '
                "A check like this finds out:</p>")
        st.html(proof("largest([-5, -2, -9])", "-2", "0"))
        st.html('<p class="cm-note">You get hints one at a time. You do the fix. '
                "The same call is run again to prove it.</p>")
    else:
        show_review(latest)
        if goal and os.environ.get("GEMINI_API_KEY"):
            with st.expander("Examples for your goal"):
                show_goal_preview(goal, auto=False)

if "scroll_to" in st.session_state:
    scroll_to(st.session_state.pop("scroll_to"))

# Drawn after the review so it counts what was just submitted.
with editor_col:
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center", key="footer"):
        history_panel(show_progress)
        show_account()

# Drawn after the review so both tabs include what was just submitted.
with practice_tab:
    st.html(_page_head("Practice", "Exercises aimed at the mistake you make most often."))
    history_panel(lambda: show_practice(tracker, current_user()))

with dashboard_tab:
    st.html(_page_head(
        "My mistakes",
        "Each distinct mistake, how often it comes up, and how many you have fixed.",
    ))
    history_panel(lambda: show_dashboard(tracker, current_user()))
