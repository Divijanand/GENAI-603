"""Practice tab: a verified exercise aimed at the student's top recurring mistake.

An exercise is generated only when the student clicks the button, so Gemini is
never called just by opening or rerunning the page.
"""
import os

import httpx
import streamlit as st
from google.genai import errors

from ai.llm_feedback import request_gemini
from database.exercises import ExerciseError, check_answer, exercise_for_user


def ask_gemini(prompt):
    return request_gemini(prompt) or ""  # an empty reply counts as a failed try


def show_practice(tracker, user_id):
    top = tracker.top_mistakes(user_id, 1)
    if top:
        st.write(f"Your most frequent mistake type so far: **{top[0]['category']}**.")
    else:
        st.write("No mistakes tracked yet, so an exercise will practice basic logic.")

    has_key = bool(os.environ.get("GEMINI_API_KEY"))
    if not has_key:
        st.info("New exercises need a Gemini key. Add GEMINI_API_KEY to your .env file.")

    if st.button("New exercise", disabled=not has_key):
        try:
            with st.spinner("Writing an exercise and testing it..."):
                exercise = exercise_for_user(tracker, ask_gemini, user_id)
        except ExerciseError:
            st.error("Could not make an exercise that passed its own tests. Please try again.")
        except (errors.APIError, httpx.RequestError, KeyError, ValueError):
            st.error("The Gemini request failed. Check your key and connection, then try again.")
        else:
            st.session_state.exercise = exercise
            st.session_state.exercise_no = st.session_state.get("exercise_no", 0) + 1

    exercise = st.session_state.get("exercise")
    if exercise is None:
        return

    st.subheader(f"Practice: {exercise.category}")
    st.write(exercise.prompt)
    st.caption(f"Write a function named {exercise.function_name}.")
    # A new key per exercise clears the previous answer.
    answer = st.text_area(
        "Your solution:", height=200, key=f"answer-{st.session_state.exercise_no}")

    if st.button("Check my solution"):
        if not answer.strip():
            st.warning("Please write your solution first.")
            return
        with st.spinner("Running the tests..."):
            passed, output = check_answer(exercise, answer)
        if passed:
            st.success("All tests passed.")
        else:
            st.error("Not all tests passed yet.")
            st.code(output, language="text")
