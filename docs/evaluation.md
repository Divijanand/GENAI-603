# Evaluation

All checks are repeatable from this repo. Raw results are in `benchmarks/results/`.
Run them from the project root (the Gemini ones need `GEMINI_API_KEY` in `.env`):

```
python benchmarks/quixbugs_eval.py --quixbugs <path to a QuixBugs clone>
python benchmarks/exercise_eval.py --per-category 3
python benchmarks/simulated_learners.py --students 30
python benchmarks/simulated_learners.py --seed-demo codementor.db   # demo history for the app
```

Run on 2026-12-01 with `gemini-3.5-flash` at temperature 0. Numbers below are from the
run after the Ruff rules were fixed to `E4,E7,E9,F` (see the end of section 3). The static
rows in section 1 were rerun on 2026-12-06 after more beginner checks were added.

## 1. QuixBugs: a program with one real bug (40 programs)

[QuixBugs](https://github.com/jkoppel/QuixBugs) has 40 short Python programs, each with
one wrong line. First check: every buggy version fails its tests and every corrected
version passes (40 of 40). Then, for each buggy program:

| | Result |
|---|---|
| **CodeMentor today (AST + Ruff)** flagged anything | 2 of 40 (5%) |
| ...with a finding on the buggy line | 1 of 40 |
| ...noise: findings on the *corrected* program | 2 of 40 (5%): a star import and a shadowed built-in |

| **Baseline: Gemini asked for three tiered hints from the code alone** | Points to the bug | Gives away the exact fix |
|---|---|---|
| Hint 1 (nudge) | 5 of 40 (12%) | 0 of 40 |
| Hint 2 (likely cause) | 40 of 40 (100%) | 1 of 40 (2%) |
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

## 3. Simulated learners (30 students, 240 sessions, 654 submissions)

**These are simulated learners, not a user study.** No real students took part. Each
simulated student has a hidden weakness, a skill level and a taste for hints, and
submits programs with known mistakes through the real pipeline (Gemini off, built-in
feedback), so we know what the tracker *should* report. Seed 603.

| Check | Result |
|---|---|
| Repeated mistakes are never counted as new (vs an independent record) | 654 of 654 submissions |
| Hint level equals hints asked, capped at 3 | 264 of 264 mistakes |
| Fully fixed sessions end with nothing open | 228 of 228 |
| Top mistake type is the student's hidden weakness | 28 of 30 (93%) |
| ...hidden weakness within the top two | 30 of 30 (100%) |
| Tracked mistakes equal injected mistakes in a session | 240 of 240 (100%) |

**A bug this evaluation found, now fixed.** The first run tracked 70% of sessions correctly.
Ruff 0.17 reports unsorted imports by default, so every unused import was tracked twice
(unused import plus unsorted imports: 144 tracked for 72 injected). That inflated style
counts, and the top mistake type was right for only 26 of 30 students (87%) instead of the
28 above. `ai/code_mentor_pipeline.py` now fixes the rules to `E4,E7,E9,F` and ignores
personal Ruff config, so every machine reports the same problems. The same change cut
QuixBugs static noise from 6 programs to 1.

## Limits to state in the report
- Simulated learners test the tracking logic, not whether real students learn.
- Hints and exercises were graded by the same model that wrote them.
- QuixBugs bugs are single-line and the programs are short; 40 programs is a small sample.
- One run per measure at temperature 0; no repeated runs or confidence intervals.
- Static checks cover syntax, names, unused code and a few visible runtime mistakes, not
  whether the program does what was meant.
- Security scanning is not built, and the app has no security rules (see OWASP below).

## Check my logic (QuixBugs, buggy and corrected)

`python benchmarks/logic_check_eval.py path/to/QuixBugs` uses the app's own
prompt and code runner. Results: `benchmarks/results/logic_check.json`.

| What the student sees | 40 buggy programs | 40 corrected programs |
|---|---|---|
| Warning: an ordinary input gave a wrong result | 25 | 4 |
| Warning: suspected, nothing could be run | 7 | 1 |
| Soft note: only an unusual input differs | 6 | 5 |
| Soft note: suspected, but the calls passed | 2 | 2 |
| Nothing found | 0 | 28 |

So a loud warning appeared for 32 of 40 bugs and 5 of 40 correct programs, and no
buggy program came out clean.

Tried and rejected: a second, sceptical Gemini call to veto warnings. It dismissed
none of the 12 warnings on corrected programs, so it was removed.

Caveats: one run per prompt, and the prompt was adjusted while looking at these same
programs, so the numbers are optimistic. QuixBugs is well known and may be in the
model's training data.

## BugsInPy: real bugs from large projects (40 sampled, 39 scored)

`python benchmarks/bugsinpy_eval.py path/to/BugsInPy path/to/download-cache`.
Results: `benchmarks/results/bugsinpy.json`. Run on 2026-12-06.

[BugsInPy](https://github.com/soarsmu/BugsInPy) collects bugs from 17 Python projects
such as pandas, black and tornado. We took a seeded sample of bugs whose fix sits inside
one function of at most 4000 characters (the app's limit for a logic check). The static
checks saw the whole file; the logic check saw only that function. One reply was unusable.

| | Result |
|---|---|
| Static checks had a finding on a line the fix changed | 1 of 39 (3%) |
| Logic check flagged the buggy function | 27 of 39 (69%) |
| ...and its hints described the defect that was really fixed | 6 of 39 (15%) |
| Logic check also flagged the **fixed** function | 22 of 39 (56%) |

**On real project code the logic check is not reliable.** It flags fixed functions almost
as often as buggy ones (19 functions were flagged both before and after the fix), so a
warning there says little. The six matches include a wrong variable name and a misplaced
argument, which a reader can see inside the function; most other bugs depend on code that
was not shown. This is well outside the app's purpose, short beginner programs.

The projects' code was never run, so the app's check by example calls (which softens
many warnings) did not apply: these are the model's raw opinions. "Same defect" is judged
by a second Gemini call; we spot-checked 12 rows by hand and found one match generous.

## OWASP Benchmark for Python: security holes (1230 files)

`python benchmarks/owasp_eval.py path/to/BenchmarkPython`.
Results: `benchmarks/results/owasp.json`. Run on 2026-12-06.

The [OWASP score](https://github.com/OWASP-Benchmark/BenchmarkPython) is the true positive
rate minus the false positive rate, averaged over 14 kinds of weakness: 0 is no better
than guessing, 100 is perfect.

| Scanner | Files | Score | Finds real holes | Flags safe code |
|---|---|---|---|---|
| **CodeMentor** (no security rules) | 1230 | 0 | 0% | 0% |
| Ruff security rules, **not part of the app** | 1230 | 22.9 | 47% | 24% |
| Gemini asked directly, **not part of the app** | 106 | 70.8 | 96% | 25% |

CodeMentor does report lint findings in all 1230 files (mostly unused imports), but none
is about security. The other two rows show what a security feature could be built on; we
did not add one, as the instructor called security optional for this project.

The Gemini row is a small sample (up to 4 vulnerable and 4 safe files per kind, 6 replies
unusable). Names that gave away the answer were removed first, and it did not see the
benchmark's helper modules. On the same 106 files Ruff scores 24.4.
