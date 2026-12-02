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

All human rating fields are empty. `feedback_summary.json` reports 21 unreviewed Gemini entries and 11 unreviewed fallback entries. Manual 1–5 scores for the five criteria remain required.

Before a full live evaluation:

```powershell
python -m evaluation.run_feedback --mode live-full
```

Full live mode processes all 30 entries from `feedback_benchmarks.py` and appends only genuinely collected rows to `feedback_review.csv`. Existing CSV rows and manually completed scores are preserved.

The CSV has empty fields for:

1. Technical correctness
2. Beginner-friendly clarity
3. Relevance
4. Progressive hint quality
5. Educational value

These fields must be completed manually. No human scores are fabricated.

Summarize after real manual review:

```powershell
python -m evaluation.summarize_feedback
```

This writes `feedback_summary.json` and reports separate counts and averages for Gemini, fallback, mocked, and uncertain feedback.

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

The following safe test modules passed when executed directly with `python -m tests.<module>`:

- `tests.test_ai_pipeline`
- `tests.test_finding_adapter`
- `tests.test_progressive_hints`
- `tests.test_llm_feedback`
- `tests.test_fallback_feedback`
- `tests.test_llm_reliability`
- `tests.test_submission_service`
- `tests.test_ai_end_to_end`

`tests.test_tracker` could not execute because pytest is not installed in the active Python environment. No package was installed.

Test modules that execute submitted or benchmark Python code were not run.

## Usability testing

`usability_checklist.md` contains an opt-in procedure, sample debugging tasks, expected behavior, a questionnaire, and observation fields. No participants or outcomes are invented.

## Known limitations

- Fingerprints without identifiable symbols can group separate mistakes.
- Exact Ruff output and syntax line classification can depend on Python/Ruff versions.
- Static analysis does not detect all runtime or semantic bugs.
- Feedback provenance requires instrumentation because the production response schema does not expose source.
- Gemini availability, quota, model configuration, and validation may limit live collection.
- Human review remains required.

## Future improvements

- Add a provenance field internally in a separately approved production interface.
- Tighten prompt symbol consistency validation.
- Add explicit Ruff rule configuration after teammate approval.
- Add security and data-flow analysis.
- Conduct real participant usability testing.

## Reproduction

```powershell
python -m evaluation.run_accuracy
python -m evaluation.run_feedback --mode mock-trial
python -m evaluation.run_feedback --mode live-trial --ids FB-001 FB-005 FB-008
python -m evaluation.run_feedback --mode live-full
python -m evaluation.summarize_feedback
```

## Suggested git commit message

```text
Add CodeMentor AI evaluation suite and Gemini feedback results
```

## Suggested pull request description

```text
Adds the static benchmark accuracy evaluation, live and trial Gemini feedback collection,
manual human-review CSV, feedback summary tooling, and student usability checklist for
CodeMentor AI.

Includes actual static metrics and live Gemini/fallback provenance, while preserving all
existing application, database, frontend, test, benchmark, and documentation files.

Remaining manual work: complete the 1–5 human ratings in evaluation/feedback_review.csv
and rerun evaluation/summarize_feedback.py.
```
