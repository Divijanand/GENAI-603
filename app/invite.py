"""Invite code for a hosted demo. Without INVITE_CODE the app is open, as before."""
import hmac
import os
import time

import streamlit as st


def admitted():
    return not os.environ.get("INVITE_CODE", "").strip() or st.session_state.get("invited", False)


def show_gate():
    st.title("CodeMentor AI")
    st.write("This is a class demo. Enter the invite code from your slip.")
    st.caption("Do not enter real passwords or private code: what you paste is sent to "
               "Google's Gemini and run on a demo server.")
    with st.form("invite"):
        typed = st.text_input("Invite code", max_chars=64)
        if not st.form_submit_button("Enter"):
            return
    wanted = os.environ["INVITE_CODE"].strip().casefold()
    if hmac.compare_digest(typed.strip().casefold().encode(), wanted.encode()):
        st.session_state.invited = True
        st.rerun()
    time.sleep(2)  # makes guessing slow
    st.error("That code is not right.")
