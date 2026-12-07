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
from urllib.parse import quote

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
from app import cloud, invite  # noqa: E402
from app.dashboard import show_dashboard  # noqa: E402
from app.logic_bugs import Tracking, recheck_all, show_checks  # noqa: E402
from app.logic_check import show_logic_check  # noqa: E402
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
        st.caption(f"Signed in as {st.session_state.display_name}")
        st.button("Sign out", on_click=_sign_out)
    else:
        cloud_on = cloud.configured()
        # A form sends both boxes together with the click, or when Enter is pressed.
        with st.expander("Sign in to keep your own history"), st.form("account", border=False):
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


def show_review(result, latest):
    """List each mistake. Hint buttons appear only on the latest submission."""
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
        if latest:
            show_logic_check(result["code"], Tracking(
                tracker, current_user(), st.session_state.session_id, result))
        return

    if latest:
        offer_ai_retry(result)

    hidden = len(result["issues"]) - MAX_EXPLAINED
    if hidden > 0:
        st.info(f"Showing the first {MAX_EXPLAINED} problems. {hidden} more were recorded; "
                "fix these and resubmit to see the rest.")
    for issue_id, issue in list(result["issues"].items())[:MAX_EXPLAINED]:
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
            try:
                shown.append(request_session_hint(
                    tracker, current_user(), st.session_state.session_id, issue_id, details))
            except (ValueError, PermissionError, KeyError):
                # e.g. an interrupted resubmit already marked this mistake as fixed
                st.warning("That mistake is no longer open. Resubmit your code to refresh the list.")
            else:
                st.rerun()


st.set_page_config(page_title="CodeMentor AI")

# ---------------------------------------------------------------------------
# Page styling (visual only). Colours, fonts and radii come from
# .streamlit/config.toml; this block adds layout and component styling.
# ---------------------------------------------------------------------------
# Line numbers for the code boxes, drawn as a background that scrolls with the
# text. Spacing must match the textarea's 21px line height and 12px top padding.
_GUTTER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="21000" '
    'font-family="Menlo, Consolas, monospace" font-size="12" fill="#6e7681" '
    'text-anchor="end">'
    + "".join(f'<text x="32" y="{27 + 21 * n}">{n + 1}</text>' for n in range(999))
    + "</svg>"
)
_PAGE_CSS = """
<style>
:root {
  --cm-accent: #2457d6;
  --cm-ink: #161b24;
  --cm-night: #10141a;
  --cm-muted: #4d535e;
  --cm-line: #d9dee7;
  --cm-break: #e5484d;
  --cm-editor: #161a20;
  --cm-editor-bar: #1f232a;
  --cm-editor-line: #2c323c;
  --cm-mono: 'JetBrains Mono', 'SF Mono', Menlo, Consolas, monospace;
}

/* Shared page geometry: content is 1120px wide, centred */
:root {
  --cm-page: 1120px;
  --cm-gutter: max(1.25rem, calc((100vw - var(--cm-page)) / 2 + 1.25rem));
  --cm-bar: 60px;
}
[data-testid="stAppViewContainer"] { overflow-x: hidden; }

/* Top bar: ink. Brand and Progress sit on it (see .cm-topbar),
   and the tabs are lifted into it as the navigation links. */
[data-testid="stHeader"] {
  height: var(--cm-bar);
  background: var(--cm-night);
}
[data-testid="stHeader"] :is(button, [data-testid="stStatusWidget"] *) { color: #e4ecf9; }
[data-testid="stDecoration"],
[data-testid="stAppDeployButton"] { display: none; }

.cm-topbar {
  position: fixed;
  inset: 0 0 auto 0;
  height: var(--cm-bar);
  padding: 0 var(--cm-gutter);
  display: flex;
  align-items: center;
  justify-content: space-between;
  z-index: 999991;
  pointer-events: none;
}
.cm-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  width: 170px;
  color: #ffffff;
  font-weight: 800;
  font-size: 1.02rem;
  white-space: nowrap;
}
.cm-brand::before, .cm-progress-link::before {
  content: "";
  flex: none;
  background: center / contain no-repeat;
}
.cm-brand::before {
  width: 12px; height: 12px;
  border-radius: 50%;
  box-shadow: 0 0 0 4px rgba(229, 72, 77, 0.25);
  background-color: var(--cm-break);
}
.cm-progress-link::before {
  width: 15px; height: 15px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%231f2933' stroke-width='2' stroke-linecap='round'%3E%3Cline x1='6' y1='20' x2='6' y2='14'/%3E%3Cline x1='12' y1='20' x2='12' y2='8'/%3E%3Cline x1='18' y1='20' x2='18' y2='4'/%3E%3C/svg%3E");
}
.cm-progress-link {
  pointer-events: auto;
  display: none;
  align-items: center;
  gap: 0.4rem;
  height: 2.1rem;
  padding: 0 0.8rem;
  margin-right: max(0px, calc(3.25rem - var(--cm-gutter)));
  border: 1px solid #cfd6dd;
  border-radius: 6px;
  background: #ffffff;
  color: var(--cm-ink) !important;
  font-size: 0.86rem;
  font-weight: 500;
  text-decoration: none !important;
  transition: border-color 0.12s ease, color 0.12s ease;
}
.cm-progress-link:hover { border-color: var(--cm-accent); color: var(--cm-accent) !important; }
.cm-progress-link:focus-visible { outline: 2px solid var(--cm-accent); outline-offset: 2px; }
/* Progress points at the panel on the Review page, so only show it there */
body:not(:has([data-testid="stTab"]:first-child[aria-selected="true"])) .cm-progress-link {
  visibility: hidden;
}
[data-testid="stElementContainer"]:has(.cm-topbar) { position: absolute; height: 0; margin: 0; }

/* Content width and spacing */
[data-testid="stMainBlockContainer"] {
  max-width: var(--cm-page);
  padding: calc(var(--cm-bar) + 2rem) 1.25rem 4rem;
}

/* Page headers */
.cm-page-head { margin: 0.5rem 0 1rem; }
.cm-page-head h1 {
  font-size: clamp(2rem, 4.2vw, 3rem);
  font-weight: 800;
  letter-spacing: -0.025em;
  line-height: 1.08;
  color: var(--cm-ink);
  margin: 0 0 0.6rem;
  padding: 0;
}
.cm-page-head p {
  color: var(--cm-muted);
  font-size: 1.1rem;
  line-height: 1.5;
  max-width: 56ch;
  margin: 0;
}
h2, h3 { color: var(--cm-ink); letter-spacing: -0.005em; }
h3 { padding-top: 0.75rem !important; }
[data-testid="stHeaderActionElements"] { display: none; }

/* Navigation: the tabs, placed in the top bar with a muted teal active state */
[data-testid="stTabs"] :is([data-baseweb="tab-list"], [role="tablist"]) {
  position: fixed;
  top: 0;
  left: calc(var(--cm-gutter) + 190px);
  height: var(--cm-bar);
  z-index: 999992;
  gap: 0.15rem;
  background: transparent;
  overflow: visible;
}
[data-testid="stTabs"] [data-baseweb="tab-border"], [data-testid="stTabs"] [role="tablist"]::after { display: none; }
[data-testid="stTab"] {
  height: var(--cm-bar);
  padding: 0 0.8rem;
  margin: 0;
  color: #9ea5b2;
  background: transparent;
  transition: color 0.12s ease;
}
[data-testid="stTab"] p { font-size: 0.9rem; font-weight: 500; }
[data-testid="stTab"]:hover { color: #ffffff; }
[data-testid="stTab"][aria-selected="true"],
[data-testid="stTab"][aria-selected="true"]:hover { color: #ffffff; }
[data-testid="stTab"][aria-selected="true"] p { font-weight: 600; }
[data-testid="stTab"]:focus-visible { outline: 2px solid var(--cm-accent); outline-offset: -6px; border-radius: 6px; }
[data-testid="stTabs"] :is([data-baseweb="tab-highlight"], .react-aria-SelectionIndicator) {
  background: var(--cm-break) !important;
  border-color: var(--cm-break) !important;
  height: 3px !important;
}
[data-testid="stTabs"] :is([data-baseweb="tab-panel"], [role="tabpanel"]) { padding-top: 0; }

/* Review page: editor column and sidebar */
.st-key-editor_actions { flex-wrap: wrap; margin-top: -0.25rem; }
.st-key-side_progress {
  background: #ffffff;
  border-color: var(--cm-line) !important;
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
  padding: 1rem 1.1rem !important;
}
.cm-side-title {
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--cm-ink);
  margin: 0;
  scroll-margin-top: calc(var(--cm-bar) + 1rem);
}
.st-key-review_result, .st-key-corrected_result { scroll-margin-top: calc(var(--cm-bar) + 1rem); }
.cm-side-note { font-size: 0.84rem; color: var(--cm-muted); margin: 0.2rem 0 0; line-height: 1.45; }
.cm-stats { margin: 0; padding: 0; list-style: none; }
.cm-stats li {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.5rem 0;
  border-top: 1px solid var(--cm-line);
  font-size: 0.88rem;
  color: var(--cm-muted);
}
.cm-stats li { margin: 0 !important; }
.cm-stats li:first-child { border-top: none; padding-top: 0; }
.cm-stats strong { color: var(--cm-ink); font-weight: 600; font-variant-numeric: tabular-nums; }
.st-key-side_progress [data-testid="stProgress"] > div > div > div { height: 6px; border-radius: 3px; }

/* Field labels */
[data-testid="stWidgetLabel"] p {
  font-size: 0.88rem;
  font-weight: 500;
  color: var(--cm-ink);
}

/* Code editor: dark charcoal, file label, line numbers.
   Newer Streamlit (1.67) has no data-baseweb="textarea", so match its test id too. */
.stTextArea :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"]) {
  display: flex;
  flex-direction: column;
  background: var(--cm-editor) !important;
  border: 1px solid var(--cm-editor-line) !important;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 18px 40px -22px rgba(16, 20, 26, 0.55);
}
.stTextArea :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"])::before {
  content: "main.py";
  display: block;
  padding: 0.45rem 0.9rem;
  background: var(--cm-editor-bar);
  border-bottom: 1px solid var(--cm-editor-line);
  color: #c4cad1;
  font: 500 0.75rem/1.2 var(--cm-mono);
  letter-spacing: 0.01em;
}
.stTextArea:has(textarea[aria-label^="Submit corrected"]) :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"])::before {
  content: "main.py  \\2014  corrected";
}
.stTextArea:has(textarea[aria-label^="Your solution"]) :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"])::before {
  content: "solution.py";
}
.stTextArea :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"]):focus-within {
  border-color: var(--cm-accent) !important;
}
.stTextArea [data-baseweb="base-input"] {
  background: transparent !important;
  flex: 1;
}
.stTextArea textarea {
  font-family: var(--cm-mono) !important;
  font-size: 13.5px !important;
  line-height: 21px !important;
  color: #e6edf3 !important;
  caret-color: #e6edf3;
  -webkit-text-fill-color: #e6edf3;
  padding: 12px 14px 12px 52px !important;
  white-space: pre;
  overflow-wrap: normal;
  tab-size: 4;
  background-color: transparent !important;
  background-image:
    url("data:image/svg+xml,__GUTTER__"),
    linear-gradient(to right, #1b2027 40px, #2c323c 40px, #2c323c 41px, transparent 41px);
  background-repeat: no-repeat, repeat-y;
  background-attachment: local, local;
  background-position: 0 0, 0 0;
}
.stTextArea textarea::placeholder {
  color: #6e7681 !important;
  -webkit-text-fill-color: #6e7681;
}
.stTextArea textarea::selection { background: #2f4a8f; }

/* Code display blocks (submitted code, test output) */
[data-testid="stCode"] pre {
  background: var(--cm-editor) !important;
  border: 1px solid var(--cm-editor-line);
  border-radius: 8px;
  padding: 0.85rem 1rem !important;
}
[data-testid="stCode"] pre code {
  color: #e6edf3;
  font-size: 13px;
  line-height: 1.6;
}
[data-testid="stCode"] .token.keyword { color: #e5806b; }
[data-testid="stCode"] .token.builtin,
[data-testid="stCode"] .token.function,
[data-testid="stCode"] .token.class-name { color: #e3c27a; }
[data-testid="stCode"] .token.string,
[data-testid="stCode"] .token.triple-quoted-string { color: #9ecb8f; }
[data-testid="stCode"] .token.number,
[data-testid="stCode"] .token.boolean { color: #7fb8d4; }
[data-testid="stCode"] .token.comment { color: #7d8590; font-style: italic; }
[data-testid="stCode"] .token.operator,
[data-testid="stCode"] .token.punctuation { color: #b5bcc5; }
[data-testid="stCode"] .token.decorator { color: #7fb8d4; }
[data-testid="stCode"] .linenumber,
[data-testid="stCode"] .react-syntax-highlighter-line-number {
  color: #6e7681 !important;
  min-width: 2.25em !important;
}
[data-testid="stCode"] button { color: #c4cad1; }

/* A caption directly above a code block reads as that block's file bar */
[data-testid="stElementContainer"]:has([data-testid="stCaptionContainer"]):has(+ [data-testid="stElementContainer"] [data-testid="stCode"]) {
  margin-bottom: -1rem;
}
[data-testid="stElementContainer"]:has(+ [data-testid="stElementContainer"] [data-testid="stCode"]) [data-testid="stCaptionContainer"] {
  background: var(--cm-editor-bar) !important;
  border: 1px solid var(--cm-editor-line);
  border-bottom: none;
  border-radius: 8px 8px 0 0;
  padding: 0.4rem 0.9rem;
  opacity: 1 !important;
  color: #c4cad1 !important;
}
[data-testid="stElementContainer"]:has(+ [data-testid="stElementContainer"] [data-testid="stCode"]) [data-testid="stCaptionContainer"] p {
  color: #c4cad1;
  font: 500 0.75rem/1.2 var(--cm-mono);
}
[data-testid="stElementContainer"]:has([data-testid="stCaptionContainer"]) + [data-testid="stElementContainer"] [data-testid="stCode"] pre {
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

/* Captions (attempt summary, notes) */
[data-testid="stCaptionContainer"] p { color: var(--cm-muted); font-size: 0.84rem; }

/* Buttons */
.stButton button {
  min-height: 2.35rem;
  padding: 0 1rem;
  font-weight: 500;
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.05);
  transition: background-color 0.12s ease, border-color 0.12s ease, color 0.12s ease;
}
.stButton button p { font-size: 0.9rem; font-weight: 500; }
[data-testid="stBaseButton-secondary"] {
  background: #ffffff;
  border: 1px solid #cfd6dd;
  color: var(--cm-ink);
}
[data-testid="stBaseButton-secondary"]:hover {
  border-color: var(--cm-accent);
  color: var(--cm-accent);
  background: #ffffff;
}
[data-testid="stBaseButton-primary"]:hover { background: #1c47b3; border-color: #1c47b3; }
.stButton button:focus-visible { box-shadow: 0 0 0 3px rgba(36, 87, 214, 0.3); }

/* Review results, hints and status messages */
[data-testid="stAlertContainer"] {
  border: 1px solid transparent;
  border-left-width: 3px;
  border-radius: 6px;
  padding: 0.7rem 0.95rem;
}
[data-testid="stAlertContainer"] p { font-size: 0.92rem; line-height: 1.5; }
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
  border-color: #f3cdc9; border-left-color: #c6362c;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {
  border-color: #cdd9f6; border-left-color: #2457d6;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
  border-color: #c8e4d4; border-left-color: #1f7a4d;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
  border-color: #efe1c4; border-left-color: #a76a12;
}
[data-testid="stAlertContainer"] code {
  background: rgba(255, 255, 255, 0.7);
  border: 1px solid rgba(31, 41, 51, 0.08);
  color: inherit;
  padding: 0.05rem 0.3rem;
}
[data-testid="stMarkdownContainer"] p code { font-size: 0.85em; }

/* Dashboard */
[data-testid="stMetric"] {
  background: #ffffff;
  border: 1px solid var(--cm-line);
  border-radius: 8px;
  padding: 0.9rem 1.1rem;
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
}
[data-testid="stMetricLabel"] p {
  font-size: 0.86rem;
  color: var(--cm-muted);
}
[data-testid="stMetricValue"] {
  font-size: 2.5rem;
  font-weight: 800;
  color: var(--cm-ink);
}
[data-testid="stDataFrame"] { border-radius: 8px; }

/* Expanders (technical details, test output, breakdowns) */
[data-testid="stExpander"] details {
  border: 1px solid var(--cm-line);
  border-radius: 8px;
  background: #ffffff;
}
[data-testid="stExpander"] summary p { font-size: 0.9rem; font-weight: 500; }
[data-testid="stExpander"] summary:hover { color: var(--cm-accent); }

/* The run proof: what the call should return next to what it did return */
.cm-proof {
  background: var(--cm-editor);
  border-radius: 12px;
  padding: 1rem 1.25rem 1.15rem;
  color: #e4ecf9;
}
.cm-proof .cm-call {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  font: 500 0.95rem/1.4 var(--cm-mono);
  overflow-wrap: anywhere;
}
.cm-proof .cm-call::before {
  content: "";
  flex: none;
  width: 11px; height: 11px;
  border-radius: 50%;
  background: var(--cm-break);
}
.cm-proof dl { display: flex; flex-wrap: wrap; gap: 0.75rem 3.5rem; margin: 0.9rem 0 0; }
.cm-proof dt { font-size: 0.82rem; color: #9ea5b2; font-weight: 400; }
.cm-proof dd {
  margin: 0.15rem 0 0;
  font: 600 2rem/1.15 var(--cm-mono);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.cm-proof dd.cm-want { color: #6fd3a0; }
.cm-proof dd.cm-got { color: #ff7b72; }
.cm-example-label { font-size: 0.86rem; color: var(--cm-muted); margin: 1.25rem 0 0.5rem; }

/* Smaller screens */
/* Tablets: stack the editor and sidebar */
@media (max-width: 900px) {
  .cm-progress-link { display: inline-flex; }
  .st-key-review_layout [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  .st-key-review_layout [data-testid="stColumn"] { min-width: 100% !important; flex: 1 1 100% !important; }
}

/* Phones: tabs drop below the bar as a full-width row */
@media (max-width: 720px) {
  .cm-brand { width: auto; font-size: 0.95rem; }
  [data-testid="stTabs"] :is([data-baseweb="tab-list"], [role="tablist"]) {
    position: relative;
    top: auto;
    left: auto;
    z-index: auto;
    width: 100%;
    height: 2.75rem;
    margin: 0 0 1.25rem;
    border-bottom: 1px solid var(--cm-line);
  }
  [data-testid="stTab"] { flex: 1 1 0; height: 2.75rem; padding: 0 0.25rem; justify-content: center; }
  [data-testid="stTab"], [data-testid="stTab"]:hover { color: var(--cm-muted); }
  [data-testid="stTab"][aria-selected="true"] { color: var(--cm-ink); }
  [data-testid="stTab"] p { font-size: 0.88rem; white-space: nowrap; }
}

@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: calc(var(--cm-bar) + 1rem) 1rem 3rem; }
  .cm-page-head p { font-size: 0.98rem; }
  .stTextArea textarea { font-size: 13px !important; }
  [data-testid="stMetric"] { padding: 0.75rem 0.9rem; }
}
</style>
""".replace("__GUTTER__", quote(_GUTTER_SVG))
st.html(_PAGE_CSS)

# The browser spell-checks text boxes, which puts red lines under variable names.
st.html("""<script>
if (!window.cmNoSpell) {
  window.cmNoSpell = true;
  const calm = () => document.querySelectorAll('textarea').forEach((box) => {
    box.spellcheck = false;
    box.setAttribute('autocorrect', 'off');
    box.setAttribute('autocapitalize', 'off');
  });
  new MutationObserver(calm).observe(document.body, {childList: true, subtree: true});
  calm();
}
</script>""", unsafe_allow_javascript=True)

# Page chrome (visual only): top bar, page headers and the Review sidebar.
_TOPBAR_HTML = """
<div class="cm-topbar">
  <span class="cm-brand">
    CodeMentor AI
  </span>
  <a class="cm-progress-link" href="#your-progress" aria-label="Jump to your progress">
    Progress
  </a>
</div>
"""

EXAMPLE_CODE = """import os


def average(numbers):
    total = 0
    for n in numbers:
        total = total + n
    return total / len(number)


scores = [72, 88, 95]
print("Average:", average(scores))
"""


def _page_head(title, subtitle):
    return f'<div class="cm-page-head"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>'


def _set_code(text):
    """Fill or empty the code box (used by Load example and Clear)."""
    st.session_state.code_input = text


def _start_new_review():
    """Clear the editor and the previous results so the next program starts fresh."""
    st.session_state.code_input = ""
    st.session_state.original_review = None
    st.session_state.corrected_review = None
    st.session_state.hints = {}
    st.session_state.session_code = None
    st.session_state.logic_bugs = {}
    st.session_state.pop("logic", None)


def scroll_to(key):
    """Bring a fresh result into view; below the editor it is easy to miss."""
    st.session_state.scrolls = st.session_state.get("scrolls", 0) + 1
    # The number makes each script new, so the browser runs it again.
    st.html(f"<script>/* {st.session_state.scrolls} */ setTimeout(() => document"
            f".querySelector('.st-key-{key}')?.scrollIntoView({{behavior: 'smooth'}}), 150)"
            "</script>", unsafe_allow_javascript=True)


def needs_fix(result):
    return bool(result["issues"]) or result["open_logic_bug"]


def show_review_sidebar():
    """A short progress summary next to the editor."""
    stats = tracker.dashboard(current_user())
    total = stats["total_mistakes"]
    fixed = round(stats["resolve_rate"] * total)
    latest = st.session_state.corrected_review or st.session_state.original_review
    reviews = latest["details"]["submission"].attempt_no if latest else 0
    with st.container(border=True, key="side_progress"):
        note = (f"You have fixed {fixed} of {total} tracked mistakes." if total
                else "Review some code to start tracking your progress.")
        st.html(f'<p class="cm-side-title" id="your-progress">Your progress</p>'
                f'<p class="cm-side-note">{note}</p>')
        st.progress(stats["resolve_rate"] if total else 0.0)
        st.html(
            '<ul class="cm-stats">'
            f'<li><span>Reviews this session</span><strong>{reviews}</strong></li>'
            '</ul>'
        )


# Local variables vanish on the next click. Keep the reviews here or the
# first result disappears as soon as someone hits Resubmit
if "original_review" not in st.session_state:
    st.session_state.original_review = None
if "corrected_review" not in st.session_state:
    st.session_state.corrected_review = None

if not invite.admitted():
    invite.show_gate()
    st.stop()

st.html(_TOPBAR_HTML)

review_tab, practice_tab, dashboard_tab = st.tabs(["Review", "Practice", "My Mistakes"])

with review_tab:
    st.html(_page_head(
        "Fix your own Python bugs",
        "Plain-language explanations and up to three hints. "
        "Logic bugs are checked by running your code.",
    ))
    with st.container(key="review_layout"):
        editor_col, side_col = st.columns([2.2, 1], gap="large")

with editor_col:
    code = st.text_area(
        "Enter your Python code below:",
        height=280,
        placeholder="Paste your Python code here",
        key="code_input",
        label_visibility="collapsed",
    )

    with st.container(horizontal=True, horizontal_alignment="right", key="editor_actions"):
        st.button("Load example", on_click=_set_code, args=(EXAMPLE_CODE,))
        st.button("Clear", on_click=_set_code, args=("",))
        review_clicked = st.button("Review Code", type="primary")

    if review_clicked:
        if not code.strip():
            st.warning("Please enter some Python code before requesting a review.")
        elif len(code) > MAX_CODE_CHARS:
            st.warning("That is too long for a review. Paste one program of up to "
                       f"{MAX_CODE_CHARS:,} characters.")
        else:
            # The same code sent again (double click, or a click while the first one
            # was still waiting) must not count its mistakes twice.
            repeat = code.strip() == st.session_state.get("session_code")
            if not repeat:
                st.session_state.session_code = None
                # A new first submission starts a new debugging session.
                try:
                    st.session_state.session_id = tracker.start_session(
                        current_user(), code.strip().splitlines()[0][:60])
                    st.session_state.session_code = code.strip()
                except Exception:
                    logging.getLogger(__name__).exception("could not start a session")
                    st.session_state.session_id = None
                st.session_state.hints = {}
                st.session_state.logic_bugs = {}
                st.session_state.pop("logic", None)
                st.session_state.original_review = None
                # Old correction belonged to the previous submission.
                st.session_state.corrected_review = None
            if st.session_state.get("session_id") is None:
                st.error("Your saved history cannot be reached. Try again shortly, or sign "
                         "out to continue as a guest.")
            elif st.session_state.original_review is None:
                st.session_state.original_review = safe_review(code)
            if st.session_state.original_review is not None:
                st.session_state.scroll_to = "review_result"

    if st.session_state.original_review is None:
        st.html('<p class="cm-example-label">Example: code that runs without an error '
                'and is still wrong</p>'
                + proof("largest([-5, -2, -9])", "-2", "0"))

    if st.session_state.original_review is not None:
        original = st.session_state.original_review
        # Filled after the resubmit button runs, so it knows if it is still the latest.
        original_area = st.container()

        # Only ask for a fix while the latest review still lists issues.
        latest = st.session_state.corrected_review or original
        if needs_fix(latest):
            corrected_code = st.text_area(
                "Submit corrected code:",
                height=300,
                placeholder="Paste your corrected Python code here",
            )

            if st.button("Resubmit Corrected Code", type="primary"):
                if not corrected_code.strip():
                    st.warning("Please enter your corrected Python code before resubmitting.")
                elif len(corrected_code) > MAX_CODE_CHARS:
                    st.warning(f"Keep it under {MAX_CODE_CHARS:,} characters.")
                elif corrected_code != (st.session_state.corrected_review or {}).get("code"):
                    # Same session, so a repeated mistake is not counted as a new one.
                    result = safe_review(corrected_code)
                    if result is not None:
                        st.session_state.corrected_review = result
                        st.session_state.scroll_to = "corrected_result"
                        if not needs_fix(result):
                            st.rerun()  # all fixed: redraw without the correction box

        corrected = st.session_state.corrected_review

        with original_area, st.container(key="review_result"):
            st.subheader("Review")
            show_review(original, latest=corrected is None)
            st.caption("Submitted code:")
            st.code(original["code"], language="python", line_numbers=True)

        if corrected is not None:
            with st.container(key="corrected_result"):
                st.subheader("Review of corrected code")
                show_review(corrected, latest=True)
                st.caption("Corrected code:")
                st.code(corrected["code"], language="python", line_numbers=True)

        if not needs_fix(corrected or original):
            st.button("Start new review", type="primary", on_click=_start_new_review)

if "scroll_to" in st.session_state:
    scroll_to(st.session_state.pop("scroll_to"))

# Drawn after the review so it counts what was just submitted.
with side_col:
    show_account()
    history_panel(show_review_sidebar)

# Drawn after the review so both tabs include what was just submitted.
with practice_tab:
    st.html(_page_head(
        "Practice",
        "Short exercises built around the mistake type you make most often.",
    ))
    history_panel(lambda: show_practice(tracker, current_user()))

with dashboard_tab:
    st.html(_page_head(
        "My mistakes",
        "Each distinct mistake from your reviews, how often it comes up, and how many you have fixed.",
    ))
    history_panel(lambda: show_dashboard(tracker, current_user()))
