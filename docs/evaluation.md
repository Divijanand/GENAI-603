# Evaluation

Three checks, all repeatable from this repo. Raw results are in `benchmarks/results/`.
Run them from the project root (the Gemini ones need `GEMINI_API_KEY` in `.env`):

```
python benchmarks/quixbugs_eval.py --quixbugs <path to a QuixBugs clone>
python benchmarks/exercise_eval.py --per-category 3
python benchmarks/simulated_learners.py --students 30
python benchmarks/simulated_learners.py --seed-demo codementor.db   # demo history for the app
```

Run on 2026-12-01 with `gemini-3.5-flash` at temperature 0.

## 1. QuixBugs: a program with one real bug (40 programs)

[QuixBugs](https://github.com/jkoppel/QuixBugs) has 40 short Python programs, each with
one wrong line. First check: every buggy version fails its tests and every corrected
version passes (40 of 40). Then, for each buggy program:

| | Result |
|---|---|
| **CodeMentor today (AST + Ruff)** flagged anything | 6 of 40 (15%) |
| ...with a finding on the buggy line | 2 of 40 (5%), both style rules landing on that line by chance, not the real bug |
| ...noise: findings on the *corrected* program | 6 of 40 (15%) |

| **Baseline: Gemini asked for three tiered hints from the code alone** | Points to the bug | Gives away the exact fix |
|---|---|---|
| Hint 1 (nudge) | 6 of 40 (15%) | 0 of 40 |
| Hint 2 (likely cause) | 40 of 40 (100%) | 3 of 40 (8%) |
| Hint 3 (steps) | 40 of 40 (100%) | 39 of 40 (98%) |

What this shows:
- **Static analysis cannot see logic bugs.** QuixBugs bugs are wrong operators, bounds and
  conditions, which AST and Ruff do not flag. CodeMentor as built is useful for
  syntax, indentation, undefined names and style, and silent on logic errors.
- **The hint ladder works.** Hint 1 never gave the fix away, and hint 2 almost never did.
  Hint 3 says what to change, which is its job, but it gives the answer away in
  nearly every case. If we want hint 3 to stop short, the prompt needs tightening.
- **Gap to close (future work):** when static analysis finds nothing, offer the same tiered
  hints from the code and the failing test, as this baseline does.

## 2. Exercise generator (24 requests, 3 per mistake type)

| | Result | Target |
|---|---|---|
| Validity: exercise whose own solution passes its own tests | 24 of 24 (100%) | 90% or more |
| Targeting: exercise practices the requested mistake type | 17 of 24 (71%) | none set |

Targeting is judged by a second Gemini call, so it is a rough check, not ground truth.
The categories overlap (a "logic" exercise can also be an "edge case" exercise), which
likely explains some misses.

## 3. Simulated learners (30 students, 240 sessions, 636 submissions)

**These are simulated learners, not a user study.** No real students took part. Each
simulated student has a hidden weakness, a skill level and a taste for hints, and
submits programs with known mistakes through the real pipeline (Gemini off, built-in
feedback), so we know what the tracker *should* report. Seed 603.

| Check | Result |
|---|---|
| Repeated mistakes are never counted as new (vs an independent record) | 636 of 636 submissions |
| Hint level equals hints asked, capped at 3 | 334 of 334 mistakes |
| Fully fixed sessions end with nothing open | 232 of 232 |
| Top mistake type is the student's hidden weakness | 26 of 30 (87%) |
| ...hidden weakness within the top two | 28 of 30 (93%) |
| Tracked mistakes equal injected mistakes in a session | 168 of 240 (70%) |

The 70% is one cause. Name, syntax and indentation mistakes were tracked exactly
(73, 52 and 65 injected, the same number tracked), but every unused import is tracked twice
(unused import plus unsorted imports, 144 tracked for 72 injected). That inflates style
counts, which is how the top mistake type was wrong for some students. Fix: choose
the Ruff rules explicitly in `ai/code_mentor_pipeline.py` instead of using its defaults.

## Limits to state in the report
- Simulated learners test the tracking logic, not whether real students learn.
- Hints and exercises were graded by the same model that wrote them.
- QuixBugs bugs are single-line and the programs are short; 40 programs is a small sample.
- One run per measure at temperature 0; no repeated runs or confidence intervals.
- Static-analysis categories only cover syntax, indentation, names and style.
- Not covered: BugsInPy, OWASP and security scanning (not built).
