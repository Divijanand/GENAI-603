"""Logic bugs found by "Check my logic" join the student's tracked mistakes.

The expected value comes from the AI, so the student has to agree before anything
is saved. A saved bug keeps its example calls: on every resubmission in the same
session they are run again, so "fixed" is proven by running the code, with no AI call.
"""
import streamlit as st

from ai.run_calls import run_calls
from database.tracker import Finding

RULE = "LOGIC"


def make_bug(calls, runs):
    """The bug shown to the student: the first ordinary call that went wrong."""
    first = next(r for r in runs if not r["ok"] and r["typical"])
    function = first["call"].split("(", 1)[0]
    return {"function": function,
            "calls": [c for c in calls
                      if c["function"] == function and c.get("typical") is not False],
            "message": f"{first['call']} should return {first['expected']}"}


def finding(bug):
    return Finding("logic", RULE, bug["message"], bug["function"])


def recheck(bug, code):
    """Run the saved calls on new code. Fixed only if every one of them now passes."""
    try:
        runs = run_calls(code, bug["calls"])
    except Exception:  # code that cannot be run is not proof of a fix
        runs = []
    failed = [r for r in runs if not r["ok"]]
    # Report the call the student saw fail, not just the first one that was saved.
    shown = sorted(runs, key=lambda r: not bug["message"].startswith(f"{r['call']} should"))
    return {"message": bug["message"],
            "fixed": len(runs) == len(bug["calls"]) and not failed,
            "run": failed[0] if failed else (shown[0] if shown else None)}


def recheck_all(code):
    """Every logic bug saved in this debugging session, tried on the new code."""
    saved = st.session_state.get("logic_bugs", {}).values()
    checks = [(bug, recheck(bug, code)) for bug in saved]
    return [check for _, check in checks], [finding(b) for b, c in checks if not c["fixed"]]


def show_checks(checks):
    for check in checks:
        run = check["run"]
        got = f" Your code gave {run['got']}." if run else " Your code could not be run."
        if check["fixed"]:
            st.success(f"Logic bug fixed, checked by running your code: {run['call']} "
                       f"now returns {run['got']}.")
        else:
            st.error(f"Logic bug still there: {check['message']}.{got}")


class Tracking:
    """Saves logic bugs for one review in the current session."""

    def __init__(self, tracker, user_id, session_id, result):
        self.tracker = tracker
        self.user_id = user_id
        self.session_id = session_id
        self.result = result

    def tracked(self, function):
        return function in st.session_state.get("logic_bugs", {})

    def track(self, bug, hints_shown):
        bug["issue_id"] = self.tracker.add_finding(
            self.session_id, self.user_id, finding(bug),
            self.result["details"]["submission"].attempt_no)
        for _ in range(hints_shown):
            self.tracker.next_hint_level(bug["issue_id"])
        st.session_state.setdefault("logic_bugs", {})[bug["function"]] = bug
        self.result["open_logic_bug"] = True  # keeps the box for corrected code open

    def hint(self, function):
        """Count a hint taken after the bug was saved."""
        bug = st.session_state.get("logic_bugs", {}).get(function)
        if bug:
            self.tracker.next_hint_level(bug["issue_id"])
