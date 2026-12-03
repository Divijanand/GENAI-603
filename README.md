# CodeMentor AI

A Streamlit app that helps beginner Python programmers find and fix mistakes in their code. It explains each problem in plain language, gives up to three hints that get more specific each time, remembers which kinds of mistakes a student keeps making, and writes practice exercises aimed at them.

Built for CSC 603 (Generative AI) by Ayra Babar, Muhammad Ahmad and Divij Anand.

## What it does

- **Review code.** Paste a program and get its mistakes with a plain-language explanation. Syntax and indentation errors are found with Python's own parser, and everything else with Ruff.
- **Three tiered hints.** Each mistake offers a gentle nudge, then the likely cause, then specific steps. Hints are requested one at a time.
- **Resubmit without double-counting.** Fixing and resubmitting the code updates the same session. A mistake that is still there is marked "seen before" and is not counted again.
- **Practice.** A button generates an exercise for the student's most frequent mistake type. The exercise is only shown if its reference solution passes its own tests, and the student can check their own solution against those tests.
- **My mistakes.** A dashboard of total mistakes, share fixed, average hint level, the most frequent mistake types and new mistakes per day.

Without a Gemini key the app still reviews code and gives hints, using built-in feedback. Only the Practice tab needs a key.

## How it works

```
pasted code -> AST + Ruff -> findings -> mistake tracker (SQLite) -> Gemini feedback and hints
                                              |                      (built-in fallback if it fails)
                                              +-> dashboard, exercise generator
```

- `ai/` analysis, feedback and hint generation. `submission_service.py` ties them together.
- `database/` the mistake tracker, a fixed mistake taxonomy, the exercise generator and the storage backends.
- `app/` the Streamlit page, with `practice.py` and `dashboard.py` for the two extra tabs.
- `benchmarks/` the evaluation scripts. `docs/evaluation.md` has the results.

A mistake is identified by its category, rule and the name involved (not its line number), which is how a resubmission recognises the same mistake.

## Getting started

You need Python 3.11 or newer.

```powershell
git clone https://github.com/Divijanand/GENAI-603.git
cd GENAI-603
pip install -r requirements.txt
copy .env.example .env
streamlit run app/main.py
```

Then open the address Streamlit prints (usually http://localhost:8501).

Open `.env` and replace the placeholder with your Gemini key (`GEMINI_API_KEY=...`) to turn on Practice and Gemini-written feedback, or delete that line to use the built-in feedback only. Never commit `.env`; it is ignored by git. If your machine also has a `GOOGLE_API_KEY` set, Google's library uses that one instead, so remove it if the wrong key is being picked up.

History is stored in a local `codementor.db` file (ignored by git) for a single local student. To fill it with simulated history for a demo:

```powershell
python benchmarks/simulated_learners.py --seed-demo codementor.db
```

Delete the file to start clean.

## Tests

```powershell
python -m pytest
```

The tests do not call Gemini, with or without a key in `.env`.

## Evaluation

Results are in [docs/evaluation.md](docs/evaluation.md):

- **QuixBugs (40 programs, one real bug each):** static analysis found almost none of them, since logic bugs need more than AST and Ruff. A Gemini hint baseline pointed at the bug by the second hint every time.
- **Exercise generator:** every generated exercise passed its own tests; about 7 in 10 were judged on target by a second Gemini call.
- **Simulated learners:** 30 simulated students check that the tracker never double-counts, escalates hints correctly and finds each student's main weakness. **These are simulated, not a user study.**

## Limitations

- Practice runs generated code and student code on your computer with a time limit and without your API keys, but it is **not a sandbox**. Use it for local demos only, and do not host it publicly without real isolation.
- The review finds syntax, indentation, undefined-name and unused-code problems. It does not find logic bugs.
- There is one local student. Supabase storage and sign-in are built and tested (`database/schema.sql`, `docs/supabase_setup.md`) but not connected to the page.
- Security scanning and the BugsInPy and OWASP benchmarks were not done.
