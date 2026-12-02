# CodeMentor AI Evaluation and AI Integration

## Project purpose

CodeMentor AI is a Python debugging and tutoring application for beginner programmers. It combines source analysis, mistake tracking, educational feedback, progressive hints, and fallback guidance.

## System architecture

The production workflow is:

`Streamlit submission -> AST and Ruff analysis -> Finding conversion -> mistake tracker -> Gemini or fallback feedback -> issue-ID feedback association -> progressive hint requests`

Existing components:

- `app/main.py`, `app/practice.py`, `app/dashboard.py`: existing Streamlit UI
- `ai/code_mentor_pipeline.py`: AST and Ruff static analysis
- `ai/finding_adapter.py`: diagnostic-to-Finding conversion
- `ai/progressive_hints.py`: hint matching and level selection
- `ai/llm_feedback.py`: Gemini prompt, response validation, and fallback handling
- `ai/fallback_feedback.py`: rule-based feedback
- `ai/submission_service.py`: workflow orchestration
- `database/tracker.py`: mistake identity and hint progression
- `database/repo_sqlite.py`: SQLite storage, including in-memory test support
- `database/taxonomy.py`: diagnostic categories

No existing project file was changed for this evaluation.

## Debugging feedback and progressive hints

The debugging feedback workflow:

1. `app/main.py` starts or reuses a coding session and passes submitted text to `process_submission()`.
2. `analyze_code()` calls `ast.parse()` and Ruff without executing the submitted program.
3. `convert_to_findings()` maps diagnostics into `Finding` values, extracting symbols where Ruff messages include backticks.
4. `MistakeTracker.submit_attempt()` fingerprints findings by category, rule key, and symbol and records new, repeated, and resolved issues.
5. `process_submission()` sends unique tracked diagnostics and the submitted source to the existing `generate_feedback()` call.
6. `generate_feedback()` uses the existing Gemini client/model and prompt to request JSON explanations and three hints, then checks the result with `validate_feedback()`.
7. `process_submission()` associates each entry with its issue ID using rule and symbol; unmatched or ambiguous entries use the existing fallback.
8. The Streamlit page immediately displays the explanation. It reveals one hint only after a hint-button click.
9. `request_session_hint()` verifies session ownership and that the issue is still open; `request_hint()` advances the database hint level, capped at three, and selects the stored hint without another Gemini call.

The model generates all three hints together. The application controls their progressive display. Resubmitting an issue calls `process_submission()` again and may request fresh feedback; simply requesting the next hint does not make a Gemini request. Hint progression is stored by mistake ID and does not advance merely from code resubmission.

The current frontend keeps displayed hint strings in Streamlit session state keyed by issue ID. The tracker stores the numeric hint level. Repeated mistakes retain the same issue fingerprint and ID. Fixed issues are removed from the current feedback view and rejected by the session-aware hint guard once resolved.

## Static analysis responsibilities

AST parses source text without executing it and reports syntax and indentation errors. Ruff runs through `python -m ruff check - --output-format json` and reports lint, style, name, import, and invalid-syntax diagnostics. The pipeline combines both result sets.

Finding conversion extracts backtick-enclosed symbols and creates category/rule/symbol Finding objects. The finding fingerprint is category + rule key + symbol. Repeated Ruff syntax findings and overlapping AST/Ruff syntax findings follow existing adapter/tracker behavior. Ruff invalid-syntax findings are removed when AST reports syntax or indentation on the same line.

## Gemini integration

The existing `generate_feedback()` prompt sends student source and verified static findings to Gemini. It requests beginner-friendly explanations and exactly three hints. `validate_feedback()` checks structure and rule consistency. `submission_service.process_submission()` matches feedback to tracked findings by rule and symbol. Unmatched or ambiguous feedback is replaced with existing fallback feedback.

Gemini provenance is not represented in the production feedback schema. The evaluation collector uses instrumentation around `request_gemini()`, existing fallback execution, and existing validation to classify results. Classification:

- `gemini`: a raw Gemini response was received and passed the existing validation against the submitted analysis.
- `fallback`: existing fallback feedback was executed.
- `mocked`: an evaluation-only patch supplied fallback for mechanics testing and did not contact Gemini.
- `uncertain`: evidence is insufficient to classify the response reliably.

## Static benchmark

`benchmarks.py` contains 30 independently defined source examples. It covers syntax, indentation, undefined names/functions, misspelled identifiers, unused imports, unused locals, style, multiple findings, duplicate findings, clean programs, runtime errors, and semantic or logical errors.

Student and benchmark source code is never executed. Expected findings are separately defined and were not copied from analyzer output.

Matching uses category, Ruff rule key or AST rule key, and extracted symbol. Findings are grouped by the existing fingerprint behavior. Repeated occurrences of the same category/rule/symbol are counted once. AST/Ruff syntax overlap is deduplicated only by the existing production adapter.

## Static evaluation methodology

Run:

```powershell
python -m evaluation.run_accuracy
```

The script reads the existing production pipeline and writes `accuracy_results.json`. It reports:

- True positives
- False positives
- False negatives
- Precision
- Recall
- F1-score
- Exact-match accuracy
- Per-benchmark actual and expected findings

Unexpected diagnostics are retained and reported as false positives; they are not silently removed.

## Actual static results

With Ruff 0.17.5 and no project `pyproject.toml`, `ruff.toml`, or `.ruff.toml`:

| Metric | Result |
|---|---:|
| Benchmarks | 30 |
| True positives | 21 |
| False positives | 3 |
| False negatives | 1 |
| Precision | 0.8750 |
| Recall | 0.9545 |
| F1-score | 0.9130 |
| Exact-match accuracy | 27/30 = 0.9000 |

The false positives represent additional legitimate diagnostics: I001 in an import-block benchmark and I001/F811 in repeated-import and redefinition cases. They were not silently discarded. BENCH-008's E711 expectation is a false negative because the effective Ruff run did not emit E711 for that source.

The effective Ruff settings were checked with `ruff check --show-settings app/main.py`. No project configuration file was found. Preview was disabled. Static analysis does not execute code and cannot infer runtime or semantic intent.

The supported diagnostic subset consists of 21 syntax, indentation, name, style, multiple-diagnostic, duplicate, and clean-code examples. The other nine examples deliberately describe runtime, semantic, or logic issues outside the current static pipeline.

| Supported diagnostic subset | Result |
|---|---:|
| Examples | 21 |
| True positives | 21 |
| False positives | 3 |
| False negatives | 1 |
| Precision | 87.50% |
| Recall | 95.45% |
| F1-score | 91.30% |
| Exact match | 18/21 = 85.71% |

The overall 27/30 exact-match score includes the nine runtime/semantic/logic examples whose expected static finding set is empty. It is not a measure of detecting runtime or semantic bugs. Those nine examples were all silent, which is an expected limitation of the current analysis pipeline.

The three false positives are legitimate, additional Ruff findings that were not in the independently defined expectations: `I001` import sorting and `F811` redefinition of an unused import. They remain reported as false positives. `BENCH-008` expected `E711`, but the actual configured Ruff invocation emitted no diagnostic for that case (one false negative). No production configuration or benchmark expectation was changed to improve scores.

## Feedback evaluation

`feedback_benchmarks.py` is separate from the static benchmark and contains 30 synthetic feedback programs so the quality evaluation is not limited to the 24 distinct findings in the static accuracy pass.

Run a mock mechanics test:

```powershell
python -m evaluation.run_feedback --mode mock-trial
```

Mock results are written to `mock_feedback_results.json`; they are not written to the genuine human-review CSV.

Run the authorized live trial:

```powershell
python -m evaluation.run_feedback --mode live-trial --ids FB-001 FB-005 FB-008
```

Trial details are written to `feedback_trial_results.json`. Trial rows are not added to the human-review CSV.

### Live trial status

The authorized trial processed three synthetic programs: FB-001 (undefined variable), FB-005 (unused import), and FB-008 (missing colon). All three:

- contacted the existing Gemini integration;
- returned nonempty JSON;
- passed the existing `validate_feedback()` checks;
- returned explanations and all three hints;
- were associated with a newly tracked in-memory issue ID;
- were classified as `gemini` by the evaluation instrumentation.

No fallback response or request error occurred in the trial. The raw trial data is retained in `feedback_trial_results.json`; it contains no API credential data.

### Full live evaluation status

The approved full live run processed all 30 synthetic feedback benchmarks and 32 production findings. The existing submission workflow produced:

- 21 genuine Gemini feedback entries
- 11 rule-based fallback entries
- 32 total CSV entries
- 0 mocked entries
- 0 uncertain entries

The Gemini API returned mixed success and failure responses during the full run, including ServerError and ClientError responses. Failed or unavailable calls followed the existing fallback path. These fallback entries are retained in `feedback_review.csv` with `feedback_source=fallback` and are excluded from genuine Gemini quality averages.

`feedback_review.csv` now contains scores and notes for all collected entries. `feedback_summary.json` currently reports:

| Source | Entries scored | Technical correctness | Beginner clarity | Relevance | Progressive hints | Educational value | Overall |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gemini | 21/21 | 4.90/5 | 4.90/5 | 5.00/5 | 4.95/5 | 4.24/5 | 4.80/5 (96.00%) |
| Fallback | 11/11 | 5.00/5 | 4.00/5 | 4.00/5 | 3.73/5 | 3.64/5 | 4.07/5 (81.45%) |

These are the existing AI-assisted review scores recorded in the CSV; the summary computes averages from those score fields. The developer has not independently confirmed review of the ratings in this task, so these results should not be described as independently verified by the developer until that confirmation is provided. The summary JSON's `method` text says scores were manually completed; reviewer identity/provenance is not encoded there, so confirm this wording before external reporting. Mocked and uncertain sources have zero entries and are not included in the Gemini averages.

The full live collection is complete. Do not rerun it unnecessarily; it sends new Gemini requests. The existing CSV has all five scoring fields populated for each Gemini/fallback entry. The current summary was generated from those recorded ratings and separates the sources.

## Personalized Practice tab

The existing Practice tab is a separate capability that reuses the same low-level Gemini request helper as code review:

1. `app/practice.py` obtains `tracker.top_mistakes(user_id, 1)`.
2. `database/exercises.py::exercise_for_user()` selects that top category (or `logic` when there is no history) and includes `tracker.llm_context(user_id)` in the prompt.
3. `build_prompt()` supplies a practice-specific request for a function name, exercise prompt, reference solution, and pytest tests.
4. `app/practice.py::ask_gemini()` calls `ai.llm_feedback.request_gemini()`. This is the same Gemini API client, environment variable, and model (`gemini-3.5-flash`) as the debugging feedback feature; there is no second API client or credential.
5. `parse_exercise()` checks for JSON and nonempty required fields. `generate_exercise()` then runs the model-provided reference solution and tests through `verify_exercise()` and retries up to three times. Only a verified exercise is stored through `tracker.repo.add_exercise()` and displayed.
6. The student answer is checked through the same `check_answer()`/`verify_exercise()` path; the app displays pass/fail and test output.

The exercise prompt and parser are distinct from the review-feedback prompt and validator. Exercise JSON is not validated with `validate_feedback()`; it has its own field parser and test-based verification.

### Existing exercise evaluation evidence

The existing `benchmarks/results/exercises.json` reports 24 requests, 24 verified exercises, and 17/24 targeted-category judgments (70.83%). The existing `benchmarks/exercise_eval.py` uses Gemini for generation and a second Gemini call for category judging. This is prior evidence of actual Gemini exercise generation, not a live interaction with the currently running Streamlit Practice tab. The targeting judge is the same model, not independent ground truth.

The reported `docs/evaluation.md` describes this run as 24 of 24 valid and 17 of 24 on target. It reports 24 generation calls; the separate category-judge calls are additional live model calls. This evidence shows that Gemini can generate and verify exercises in a previously configured environment, while the current isolated-pytest environment mismatch remains a separate blocker.

### Practice request failure: reported click and authorized reproduction

The Practice page catches `google.genai.errors.APIError`, `httpx.RequestError`, `KeyError`, and `ValueError`, then displays the generic message “The Gemini request failed. Check your key and connection, then try again.” It does not log the exception type or API status code. The original user-reported click still has no request trace, so it cannot be proven to have failed for the same reason as the controlled reproduction.

After authorization, one synthetic `exercise_for_user()` invocation used an in-memory tracker with recurring `name` mistakes and the existing Practice prompt/client. Prompt instrumentation confirmed the `name` category and recurring-category context were included. The single Gemini request failed with `google.genai.errors.ClientError`, HTTP status **429**, status **`RESOURCE_EXHAUSTED`**. This establishes that the API returned a resource-exhaustion response in the controlled attempt; the status alone does not distinguish a rate limit from a project/quota limit. No response payload was returned, no exercise was parsed or stored, and no generated/student code ran. The UI was not browser-tested in this attempt.

This reproduction establishes an API-side failure for that request, rather than a response-validation or exercise-verification failure. It does not establish that the earlier user-reported click had the same cause. Do not retry live Practice generation without approval. The prior review-feedback Gemini trial used the same helper and model successfully at an earlier time, but that does not diagnose the current API status.

The full review-feedback collection previously logged Gemini `ServerError` and `ClientError` exception classes. The logs did not contain status codes or response details, so they do not establish the cause of those earlier failures.

### Reproducible environment issue found in exercise verification

The current interpreter is Python 3.14.2 at `C:\\Python314\\python.exe`. Pytest 9.2.0 is installed in the per-user site-packages directory, but `database/exercises.py::verify_exercise()` launches `python -I -m pytest`. Isolated mode disables the user site, and `python -I -m pytest --version` fails with `No module named pytest`. The existing personalized exercise generation test therefore fails after its three known fixture attempts, with:

`ExerciseError: could not produce a verified exercise: reference solution failed its tests: ... No module named pytest`

In this environment that verifier failure is handled by the Practice page's separate “Could not make an exercise that passed its own tests” message; it does not explain the exact generic Gemini-request message the user observed. It is an independently reproduced blocker that could prevent any valid live Gemini exercise from being accepted under this interpreter setup.

No teammate or production file was modified. The smallest environment-level remedy is to run the application from a project virtual environment with the existing requirements installed into that environment, so pytest is visible to the isolated child interpreter. No dependency was installed as part of this verification. This verifier issue was not reached during the authorized live attempt because Gemini returned 429 before any response could be parsed. After the API issue is resolved, if the verifier still fails, the owner of `database/exercises.py` should review the isolation/test-runner configuration before any code change is approved.

### Exercise execution safety

`verify_exercise()` runs model-provided solution and test source in a child Python process with a timeout, temporary directory, isolated mode, and a filtered environment. The module explicitly notes this is not a hardened sandbox. `check_answer()` runs student-supplied answer code through the same mechanism. No generated exercise or student answer code was executed during this verification. Real Practice verification requires a user-authorized run and acceptance of this existing execution behavior.

## Existing frontend integration

`app/main.py` already:

- Calls `process_submission()`
- Starts a tracker session
- Displays submission counts
- Associates feedback and hint buttons with issue IDs
- Calls `request_session_hint()` for session and issue authorization
- Shows clean-code success

`app/dashboard.py` and `app/practice.py` are existing teammate interfaces and are unchanged.

## Automated test status

Active interpreter and dependencies checked:

- Python 3.14.2: `C:\\Python314\\python.exe`
- pytest 9.2.0 and Streamlit 1.68.0 are now installed.
- Google GenAI SDK 3.3.0, Ruff 0.17.5, httpx 0.29.0, python-dotenv 1.2.4, and OpenAI 3.51.0 are installed.
- Supabase is absent, but the active Streamlit app constructs `SqliteRepo`; Supabase is not needed for this local workflow.
- No packages were installed during verification.

Actual safe test outcomes:

| Command/scope | Result |
|---|---|
| AI pipeline, finding adapter, progressive hints, feedback validation, fallback, reliability, submission service, end-to-end integration, tracker | 13 passed |
| Safe Streamlit review/hints/resubmit/clean-code/dashboard/key-gating scenarios | 6 passed, 2 deselected |
| Exercise parser tests | 4 passed, 6 deselected |
| Practice key-gating and mocked failed-request UI behavior | 2 passed, 6 deselected |
| Personalized exercise category/store test with fixed `GOOD` fixture | 1 failed because isolated child Python cannot import pytest |

The test modules that execute exercise/reference/answer source (`test_exercises.py` execution tests and `test_app.py::test_practice_generates_and_checks_an_exercise`) were not run. The Streamlit browser automation attempt could not start because its Playwright Chromium executable is unavailable; no browser interaction is claimed. The app responded to an HTTP readiness check, but no browser-driven live UI submission was completed.

The existing end-to-end tests confirm mocked feedback association, independent hint progression, authorization checks, repeated/resolved state, clean-code Gemini skipping, and fallback on network failures. The live review trial separately confirms that real Gemini responses passed validation through the production submission service.

## Usability testing

`usability_checklist.md` contains an opt-in procedure, sample debugging tasks, expected behavior, a questionnaire, and observation fields. No participants or outcomes are invented. The authorized synthetic Practice request returned 429 `RESOURCE_EXHAUSTED`; an additional live Practice attempt requires approval.

## Known limitations

- Fingerprints without identifiable symbols can group separate mistakes.
- Exact Ruff output and syntax line classification can depend on Python/Ruff versions.
- Static analysis does not detect all runtime or semantic bugs.
- Feedback provenance requires instrumentation because the production response schema does not expose source.
- Gemini availability and response validation may limit live collection. Earlier feedback collection logged `ServerError` and `ClientError` exception classes but no status code or body, so quota/rate limits were not established.
- The Practice tab shows a generic error for several exception classes and does not record enough diagnostic detail to identify the user's specific reported failure.
- `verify_exercise()` cannot find user-site pytest under isolated mode in the currently selected interpreter.
- The exercise verification subprocess is not a hardened sandbox; it runs generated reference code, generated tests, and student answers.
- Browser automation was blocked by the missing Playwright Chromium binary; the live Streamlit UI was not directly exercised by this agent.
- AI feedback review notes show that some level-3 hints state the exact code edit, and some examples suggest arbitrary values. Gemini asks not to provide the complete corrected program, but the current validation checks only structure/rule counts and does not assess hint pedagogy.
- Existing score values are present but developer verification of the AI-assisted review has not been confirmed.

## Future improvements

- Add a provenance field internally in a separately approved production interface.
- Tighten prompt symbol consistency validation.
- Add explicit Ruff rule configuration after teammate approval.
- Coordinate with the Practice implementation owner on the isolated pytest environment and safely logged API diagnostics.
- Add security and data-flow analysis.
- Conduct real participant usability testing.

## Reproduction

```powershell
# Install declared project dependencies in the selected environment.
python -m pip install -r requirements.txt

# Launch Streamlit.
streamlit run app/main.py

# Safe AI, tracker, and integration tests.
$env:PYTHONDONTWRITEBYTECODE = "1"
python -m pytest -q -p no:cacheprovider tests/test_ai_pipeline.py tests/test_finding_adapter.py tests/test_progressive_hints.py tests/test_llm_feedback.py tests/test_fallback_feedback.py tests/test_llm_reliability.py tests/test_submission_service.py tests/test_ai_end_to_end.py tests/test_tracker.py

# Safe frontend review/hint/resubmit/key-gating coverage.
python -m pytest -q -p no:cacheprovider tests/test_app.py -k "review_lists_and_tracks_mistakes or hints_escalate_and_stop_at_three or resubmit_does_not_recount_and_old_buttons_go_away or clean_code_and_syntax_error or dashboard_counts_each_mistake_once or practice_needs_a_key"

# Exercise JSON parser tests only (does not run exercise source).
python -m pytest -q -p no:cacheprovider tests/test_exercises.py -k "parse_tolerates_markdown_fences or parse_rejects_bad_replies"

# Practice key-gating and mocked failure rendering (no live Gemini request).
python -m pytest -q -p no:cacheprovider tests/test_app.py -k "practice_needs_a_key or practice_reports_a_failed_request"

# Reproduce the isolated pytest environment issue without executing exercise code.
python -I -m pytest --version

# Static evaluation; benchmark source is parsed, not executed.
python -m evaluation.run_accuracy

# Use the existing live trial and full collection artifacts; do not rerun them unnecessarily.

# Recomputes feedback_summary.json from the existing scored CSV.
python -m evaluation.summarize_feedback
```

The installed pytest package is in the current interpreter's user site. The exercise verifier launches `python -I -m pytest`, which cannot see that user-site package. Run the application and tests in a project virtual environment with the declared dependencies installed into that environment before retrying Practice. Supabase is absent but is not required for the currently wired local SQLite app. Never print or paste the API credential.

## Manual Streamlit testing

Browser automation could not launch because its Playwright Chromium executable is unavailable. The local app responded to an HTTP readiness check, but no browser-driven action or frontend live Gemini response is claimed. Follow the A–H and Practice instructions in `usability_checklist.md`. Use a disposable database. Practice verification and answer-checking execute generated/student code via the existing timeout subprocess and are not a hardened sandbox.

## Suggested git commit message

```text
Add CodeMentor AI evaluation suite and Gemini feedback results
```

## Suggested pull request description

```text
Adds static benchmark accuracy results, real Gemini/fallback feedback evaluation results,
Practice tab verification findings, and student workflow/manual testing documentation for
CodeMentor AI.

Includes actual static metrics and live Gemini/fallback provenance, while preserving all
existing application, database, frontend, test, benchmark, and documentation files.

Remaining manual work: confirm the AI-assisted feedback ratings, run the application in a
virtual environment where isolated pytest is available, and complete the live Practice tab
verification. No application changes are included.
```
