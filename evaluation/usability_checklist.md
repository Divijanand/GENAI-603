# CodeMentor AI Student Usability Checklist

This document defines an optional, authorized participant procedure. It does not report invented participants or results.

## Automated verification distinction

Automated tests verify implementation behavior with in-memory databases and mocked Gemini failures. They do not establish that real students understand or learn from the interface.

## Developer verification results (2026-12-02)

These are developer/automated checks, not independent participant usability results:

- Safe AI integration/reliability/tracker pytest selection: **13 passed**.
- Safe Streamlit review, hint, resubmit, clean-code, dashboard, and key-gating selection: **6 passed, 2 deselected**.
- Exercise JSON parser tests: **4 passed, 6 deselected**.
- Practice tab key-gating and mocked failed-request behavior: **2 passed, 6 deselected**.
- Personalized exercise category/store test with a fixed known fixture: **failed** because `verify_exercise()` starts `python -I -m pytest`, while pytest is installed only in the current interpreter's user site. The isolated subprocess reports `No module named pytest`; no student code was run.
- Full generated-exercise/student-answer tests were not run because they execute Python source.
- No browser-driven verification was completed: the browser automation tool lacked its Playwright Chromium executable.

### Actual live AI evidence

- The existing review feedback live trial used three synthetic submissions through `process_submission()`. All three contacted Gemini, passed the existing feedback validator, produced an explanation and three hints, and were associated with tracked issue IDs.
- The prior full review feedback run produced 21 Gemini and 11 fallback feedback entries.
- Existing exercise evaluation reports 24/24 real Gemini-generated exercises verified and 17/24 on-target judgments (70.83%) from a second Gemini judge. This is historical batch evidence, not a direct test of the current UI click.
- Practice API failure detail from the reported click is unavailable. The UI catches the exception and displays a generic message without logging its type or status. Do not infer quota or network cause from that message.
- In one separately authorized synthetic `exercise_for_user()` invocation, the real Practice prompt included recurring `name`-category context, but its single Gemini request returned `ClientError`, HTTP 429 `RESOURCE_EXHAUSTED`. The response did not reach parsing or exercise verification; no exercise was returned/stored and no generated/student code ran. This confirms resource exhaustion on this controlled request, but cannot distinguish rate limiting from project/quota limits or prove the original UI click had the same cause. Do not make another live Practice request without approval.

### Practice tab actual observation

| Source | Observation | Result |
|---|---|---|
| User-reported, not independently reproduced in browser | Practice showed the top category `name`, then clicking **New exercise** showed “The Gemini request failed. Check your key and connection, then try again.” | The exception/status for that original click remains unknown. A separate authorized synthetic invocation through the existing Practice generation path returned HTTP 429 `RESOURCE_EXHAUSTED` for its one Gemini request. This is an API-side failure, but does not prove the user-reported click had the same cause or distinguish rate limiting from project/quota limits. The verifier's isolated subprocess also cannot import pytest in this environment; that causes a different UI error if a response reaches verification. |

## Participant procedure

1. Give the participant a synthetic Python task only; do not use private code or personal data.
2. Ask the participant to submit code with an undefined variable.
3. Ask the participant to submit code with a syntax error.
4. Ask the participant to submit code containing two independent mistakes.
5. Ask the participant to request each hint level and stop before resubmission.
6. Ask the participant to resubmit without correcting a repeated mistake.
7. Ask the participant to correct one of two mistakes and resubmit.
8. Ask the participant to submit a clean program.
9. Observe whether resolved mistakes leave the hint workflow and whether repeated mistakes preserve identity.
10. Record only direct observations and participant-provided answers.

## Example tasks

- Print a variable named `score` without assigning it.
- Submit `if True` without a colon.
- Submit `print(first_name); print(last_name)`.
- Correct only `first_name` while leaving `last_name` unresolved.
- Submit `score = 95` and print it.

## Expected workflow behavior

- Static analysis should identify supported mistakes without executing submitted code.
- Feedback should explain each tracked mistake and provide three hint levels.
- Repeated mistakes should retain issue identity and hint progression.
- Corrected mistakes should become resolved.
- Clean code should skip issue feedback and Gemini requests.
- Unauthorized or resolved hint requests should be rejected.
- Gemini failure should produce built-in fallback feedback.

## Manual application verification

The following instructions use the existing Streamlit interface. Before live tests, ensure the app is running with the intended environment and a local/temporary database. Each code submission containing findings can make a Gemini request. Do not repeat the live tests unnecessarily. The current Practice tab generates and runs tests against model-provided code; its existing subprocess is not a hardened sandbox.

### A — Undefined variable

1. In **Review code**, paste:

   ```python
   print(score)
   ```
2. Click **Review Code**.
3. Pass if the UI reports an `F821`/name finding for `score`, displays an explanation, and initially shows no hints.
4. Click **Get a hint**, then **Get another hint** twice.
5. Pass if each click reveals exactly the next hint, the three hints become progressively more specific, and the button stops after level 3.
6. Confirm the explanation/hints are personalized Gemini content only if the configured request succeeded; fallback text must not be presented as Gemini.

### B — Syntax error

1. In a new **Review code** submission, paste:

   ```python
   if True
   print("Hello")
   ```
2. Click **Review Code**.
3. Pass if an AST syntax diagnostic is shown and the overlapping Ruff `invalid-syntax` diagnostic is not separately tracked for the same line.
4. Confirm the explanation describes the missing colon. If the key is unavailable, the UI intentionally substitutes its local syntax explanation.

### C — Multiple independent mistakes

1. Submit:

   ```python
   print(first_name)
   print(last_name)
   ```
2. Pass if two separate `F821` issues, explanations, and tracked issue IDs are displayed.
3. Click **Get a hint** for only one issue.
4. Pass if only that issue shows Hint 1; clicking the other issue should independently show its own Hint 1.

### D — Repeated mistake and hint state

1. After Test A or C, use **Submit corrected code** to enter the same incorrect code and click **Resubmit Corrected Code** (this keeps the same session).
2. Pass if the issue is counted as **seen before**, keeps its issue identity, and its hint level does not advance merely because code was resubmitted.
3. Requesting the next hint should advance that issue only. Hint requests should not make a Gemini call.
4. A repeated code submission may call Gemini again because it re-runs `process_submission()`.

### E — Partially corrected code

1. Starting with Test C's same debugging session, enter:

   ```python
   first_name = "Alex"
   print(first_name)
   print(last_name)
   ```
2. Click **Resubmit Corrected Code**.
3. Pass if `first_name` is resolved and `last_name` remains open/repeated, with the remaining issue retaining its own hint progression.

### F — Completely corrected code

1. In that same session, enter:

   ```python
   first_name = "Alex"
   last_name = "Smith"
   print(first_name)
   print(last_name)
   ```
2. Click **Resubmit Corrected Code**.
3. Pass if the remaining issue becomes resolved, the current result reports no issues, and the submission service makes no Gemini feedback request for the clean code.

### G — Gemini failure and fallback

Use the isolated mocked test, not a deliberately invalid API key:

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
python -m tests.test_llm_reliability
python -m tests.test_ai_end_to_end
python -m pytest -q -p no:cacheprovider tests/test_app.py -k "practice_reports_a_failed_request"
```

Pass if review-feedback API/network failures return the rule-based fallback, while the Practice tab's mocked empty response shows its exercise-generation failure UI. These mocked tests do not establish a live Practice API result.

### H — Hint authorization

Use existing in-memory integration tests:

```powershell
python -m tests.test_ai_end_to_end
```

Pass if a different user, nonexistent issue, and resolved issue cannot request a hint. The Streamlit UI does not expose a control for selecting arbitrary issue IDs.

### Personalized Practice exercise verification

The Practice tab itself can be manually tested after resolving the API resource-exhaustion response and the isolated-pytest environment issue. The one authorized synthetic Practice request has already been used; obtain approval before any additional live Practice request:

1. If relaunching the app, use a unique temporary SQLite database in the same PowerShell window:

   ```powershell
   $env:CODEMENTOR_DB = Join-Path $env:TEMP ("codementor-practice-" + [guid]::NewGuid().ToString("N") + ".db")
   streamlit run app/main.py
   ```

   Do not point the test at an existing student/application database.
2. Obtain a recurring mistake category by submitting synthetic code in **Review code** (for example, `print(score)`) and resubmitting the same mistake within that session.
3. Open **Practice** and confirm the page states the top category (for example, `name`).
4. Click **New exercise** only after securing approval for another live Gemini request.
5. Pass if a prompt and function name appear and the category/description align with the user's recurring category. This occurs only if Gemini responds and the generated reference solution passes its tests.
6. Enter a solution and click **Check my solution**. Pass if the UI reports “All tests passed.” for a correct answer or shows “Not all tests passed yet.” with test output for an incorrect answer.
7. Record API/verification errors exactly. The current Practice UI has no fallback exercise generator or provenance indicator, so do not claim Gemini-generated content if the request outcome is unknown.
8. Do not test with arbitrary/untrusted code. `check_answer()` executes the submitted answer in a child process with a timeout, but it is not a hardened sandbox.

**Current blocker:** the current Python interpreter's pytest package is installed in user site-packages, but the exercise verifier uses isolated Python (`-I`) and cannot import it. A correct exercise may therefore fail verification before it is displayed. The source files are teammate-owned/read-only for this task; use a project environment where pytest is installed in the venv's site-packages or coordinate with the owner before changing verifier code.

## Usability questionnaire

1. Were the detected mistakes easy to understand?
2. Did the explanation identify the actual issue?
3. Did each hint become more specific?
4. Did hint 3 remain educational instead of hiding the complete solution?
5. Was it clear which mistake was repeated or resolved?
6. Did the interface make resubmission clear?
7. What information was missing or confusing?
8. What should be changed first?

## Actual observations

| Participant | Task | Observation | Participant response | Severity |
|---|---|---|---|---|
| Not conducted |  |  |  |  |

No independent student participants or outcomes are reported.
