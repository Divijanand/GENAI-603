"""A ceiling on Gemini calls for a hosted demo.

Off on your own computer. When INVITE_CODE is set (a hosted copy) each browser
visit gets AI_CALLS_PER_VISITOR calls and the whole server AI_CALLS_PER_DAY.
Reloading the page starts a new visit, so the daily number is the real ceiling.
Both are counted in memory and start again if the server restarts.
"""
import os
import threading
from datetime import date

import streamlit as st

_lock = threading.Lock()
_today = {"day": None, "calls": 0}


class AILimitReached(Exception):
    pass


def _limit(name, hosted_default):
    default = hosted_default if os.environ.get("INVITE_CODE", "").strip() else 0
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def exhausted():
    mine = _limit("AI_CALLS_PER_VISITOR", 25)
    everyone = _limit("AI_CALLS_PER_DAY", 200)
    today = _today["calls"] if _today["day"] == date.today() else 0
    return bool((mine and st.session_state.get("ai_calls", 0) >= mine)
                or (everyone and today >= everyone))


def spend():
    """Count one call to Gemini, or refuse it."""
    with _lock:
        if exhausted():
            raise AILimitReached("This demo's AI limit is used up. "
                                 "The syntax and lint checks still work.")
        if _today["day"] != date.today():
            _today.update(day=date.today(), calls=0)
        _today["calls"] += 1
        if _limit("AI_CALLS_PER_VISITOR", 25):
            st.session_state["ai_calls"] = st.session_state.get("ai_calls", 0) + 1
