"""Practice tab: a verified exercise aimed at the student's top recurring mistake.

An exercise is generated only when the student clicks the button, so Gemini is
never called just by opening or rerunning the page.
"""
import os
import time

import httpx
import streamlit as st
from google.genai import errors

from ai.ai_budget import AILimitReached
from ai.llm_feedback import request_gemini
from database.exercises import ExerciseError, check_answer, exercise_for_user, count_tests

BUSY_CODES = (429, 500, 503, 504)  # worth another try; the service is overloaded


def ask_gemini(prompt, tries=3):
    """One Gemini call, retried a couple of times when the service is busy."""
    for attempt in range(tries):
        try:
            return request_gemini(prompt) or ""  # an empty reply counts as a failed try
        except errors.APIError as error:
            if error.code not in BUSY_CODES or attempt == tries - 1:
                raise
        except httpx.TimeoutException:
            raise  # already waited the full timeout; do not triple it
        except httpx.TransportError:  # dropped or switched network
            if attempt == tries - 1:
                raise
        time.sleep(2 ** (attempt + 1))


def describe(error):
    """What went wrong, safe to show on screen (never the API key)."""
    text = f"{type(error).__name__}: {error}"
    key = os.environ.get("GEMINI_API_KEY")
    return text.replace(key, "[key hidden]") if key else text


def show_problem(summary, error):
    st.error(summary)
    with st.expander("Technical details"):
        st.code(describe(error), language="text")


def generate(tracker, user_id):
    try:
        with st.spinner("Writing an exercise and testing it..."):
            exercise = exercise_for_user(tracker, ask_gemini, user_id)
    except AILimitReached as error:
        st.warning(str(error))
    except ExerciseError as error:
        show_problem("Gemini replied, but no exercise passed its own tests. Please try again.", error)
    except errors.APIError as error:
        show_problem("Gemini refused or could not handle the request. Check your key and model access.", error)
    except (httpx.RequestError, KeyError, ValueError) as error:
        show_problem("Could not reach Gemini. Check your key and connection, then try again.", error)
    except Exception as error:  # keep the rest of the page working whatever happens
        show_problem("Something unexpected went wrong while making the exercise.", error)
    else:
        st.session_state.exercise = exercise
        st.session_state.exercise_no = st.session_state.get("exercise_no", 0) + 1
        st.session_state.pop("exercise_result", None)


def show_result(passed, output):
    done, failed = count_tests(output)
    total = done + failed
    if passed:
        st.success(f"All {total} tests passed." if total else "All tests passed.")
        return
    if output == "timed out":
        st.error("Your code ran for more than 10 seconds. Look for a loop that never ends.")
        return
    if total:
        st.error(f"{done} of {total} tests passed. Keep going, you are close.")
    else:
        st.error("Your code could not run. Look for a typo or a missing colon, then check again.")
    with st.expander("See the test output"):
        st.code(output, language="text")


def show_practice(tracker, user_id):
    top = tracker.top_mistakes(user_id, 1)
    if top:
        st.write(f"Your most frequent mistake type so far: **{top[0]['category']}**.")
    else:
        st.write("No mistakes tracked yet, so an exercise will practice basic logic.")

    has_key = bool(os.environ.get("GEMINI_API_KEY"))
    if not has_key:
        st.info("New exercises need a Gemini key. Add GEMINI_API_KEY to your .env file.")

    if st.button("New exercise", disabled=not has_key, type="primary"):
        generate(tracker, user_id)

    exercise = st.session_state.get("exercise")
    if exercise is None:
        return

    with st.container(key="practice_bench"):
        task, work = st.columns([1, 1.15], gap="medium")
    with task:
        st.subheader(f"Practice: {exercise.category}")
        st.write(exercise.prompt)
        st.caption(f"Write a function named {exercise.function_name}.")
    with work:
        # A new key per exercise clears the previous answer.
        answer = st.text_area(
            "Your solution:", height=300, key=f"answer-{st.session_state.exercise_no}")

        if st.button("Check my solution", type="primary"):
            if not answer.strip():
                st.warning("Please write your solution first.")
                return
            with st.spinner("Running the tests..."):
                passed, output = check_answer(exercise, answer)
            show_result(passed, output)
