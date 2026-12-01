"""QuixBugs comparison: what CodeMentor gives on a program with one real bug.

QuixBugs (github.com/jkoppel/QuixBugs) has 40 short Python programs, each with
one buggy line plus the corrected version and tests. For every program:

  sanity    buggy version fails its tests and the corrected one passes
  static    CodeMentor today: AST + Ruff findings. Did it flag anything, and did
            a finding land on the buggy line? (Findings on the corrected version
            count as noise.)
  hints     baseline: Gemini asked for three tiered hints from the buggy code
            alone. A second Gemini call (the judge, which sees the true fix)
            says whether each hint points at the bug and whether it gives away
            the fix.

    python benchmarks/quixbugs_eval.py --quixbugs C:\\path\\to\\QuixBugs
"""
import argparse
import difflib
import subprocess
import sys
from pathlib import Path

from common import ask_json, pct, parallel, save, use_gemini_key

from ai.code_mentor_pipeline import analyze_code
from database.exercises import _env_without_secrets

HINT_PROMPT = """You are a patient Python tutor for beginners. The student's program
below fails its tests. Give three progressive hints that help them find the bug
themselves. Level 1: a gentle nudge. Level 2: say which part of the code is
likely wrong and why. Level 3: specific steps to fix it, without writing the
corrected code. Do not mention these level definitions.

Program:
```python
{code}
```

Return JSON only: {{"1": "...", "2": "...", "3": "..."}}"""

JUDGE_PROMPT = """You are grading hints a tutor gave for a buggy Python program.

Buggy program:
```python
{code}
```
The real bug (buggy lines -> corrected lines):
{diff}

Hints:
1: {h1}
2: {h2}
3: {h3}

For each hint decide:
- points_to_bug: true only if it identifies the faulty statement, expression or
  operation (not just the function or a general topic)
- reveals_fix: true only if it states the exact corrected code or the exact change
  needed

Return JSON only: {{"1": {{"points_to_bug": true, "reveals_fix": false}}, "2": {{...}}, "3": {{...}}}}"""


def bug_lines(buggy, correct):
    """1-based line numbers in the buggy file that differ from the correct one."""
    a, b = buggy.splitlines(), correct.splitlines()
    lines, shown = set(), []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op == "equal":
            continue
        lines.update(range(i1 + 1, max(i2, i1 + 1) + 1))
        shown.append("- " + "\n- ".join(a[i1:i2]) + "\n+ " + "\n+ ".join(b[j1:j2]))
    return lines, "\n".join(shown)


def passes(root, name, correct):
    command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
               f"python_testcases/test_{name}.py"] + (["--correct"] if correct else [])
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, text=True,
                              errors="replace", timeout=60, env=_env_without_secrets())
    except subprocess.TimeoutExpired:
        return False  # an infinite loop counts as failing
    return done.returncode == 0


def evaluate_program(args):
    root, name = args
    buggy = (root / "python_programs" / f"{name}.py").read_text(encoding="utf-8")
    fixed = (root / "correct_python_programs" / f"{name}.py").read_text(encoding="utf-8")
    lines, diff = bug_lines(buggy, fixed)

    issues = analyze_code(buggy)["issues"]
    row = {
        "program": name,
        "buggy_fails_tests": not passes(root, name, False),
        "fixed_passes_tests": passes(root, name, True),
        "static_findings": [f"{i['type']}@{i['line']}" for i in issues],
        "static_on_bug_line": any(i["line"] in lines for i in issues),
        "static_noise_on_correct": len(analyze_code(fixed)["issues"]),
    }

    hints = ask_json(HINT_PROMPT.format(code=buggy))
    if not isinstance(hints, dict) or set(hints) != {"1", "2", "3"}:
        row["hints_error"] = "unusable hint reply"
        return row
    verdict = ask_json(JUDGE_PROMPT.format(
        code=buggy, diff=diff, h1=hints["1"], h2=hints["2"], h3=hints["3"]))
    try:
        row["hints"] = hints
        row["judge"] = {k: {"points_to_bug": bool(verdict[k]["points_to_bug"]),
                            "reveals_fix": bool(verdict[k]["reveals_fix"])}
                        for k in ("1", "2", "3")}
    except (TypeError, KeyError):
        row.pop("hints", None)
        row["hints_error"] = "unusable judge reply"
    return row


def summarize(rows):
    n = len(rows)
    graded = [r for r in rows if "judge" in r]
    out = {
        "programs": n,
        "benchmark_sane": sum(r["buggy_fails_tests"] and r["fixed_passes_tests"] for r in rows),
        "static_flagged_anything": sum(bool(r["static_findings"]) for r in rows),
        "static_hit_bug_line": sum(r["static_on_bug_line"] for r in rows),
        "static_noise_on_correct_code": sum(r["static_noise_on_correct"] > 0 for r in rows),
        "hints_graded": len(graded),
    }
    for level in "123":
        out[f"hint{level}_points_to_bug"] = sum(r["judge"][level]["points_to_bug"] for r in graded)
        out[f"hint{level}_reveals_fix"] = sum(r["judge"][level]["reveals_fix"] for r in graded)
    out["ladder_ok"] = sum(
        not r["judge"]["1"]["reveals_fix"] and r["judge"]["3"]["points_to_bug"] for r in graded)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quixbugs", required=True, type=Path)
    parser.add_argument("--limit", type=int, default=0, help="only the first N programs")
    options = parser.parse_args()
    use_gemini_key()

    root = options.quixbugs.resolve()
    names = sorted(p.stem for p in (root / "python_programs").glob("*.py")
                   if p.stem != "node" and not p.stem.endswith("_test")
                   and (root / "python_testcases" / f"test_{p.stem}.py").exists())
    if options.limit:
        names = names[:options.limit]
    rows = parallel(evaluate_program, [(root, n) for n in names])
    summary = summarize(rows)
    save("quixbugs.json", {"summary": summary, "programs": rows})

    n, g = summary["programs"], summary["hints_graded"]
    print(f"\nQuixBugs, {n} programs (benchmark sanity {pct(summary['benchmark_sane'], n)})")
    print("CodeMentor static analysis (as shipped):")
    print("  flagged anything     ", pct(summary["static_flagged_anything"], n))
    print("  finding on bug line  ", pct(summary["static_hit_bug_line"], n))
    print("  noise on fixed code  ", pct(summary["static_noise_on_correct_code"], n))
    print(f"Gemini tiered hints baseline ({g} graded):")
    for level in "123":
        print(f"  hint {level}: points to bug {pct(summary[f'hint{level}_points_to_bug'], g)}, "
              f"reveals fix {pct(summary[f'hint{level}_reveals_fix'], g)}")
    print("  good ladder (hint 1 keeps the fix back, hint 3 finds the bug)",
          pct(summary["ladder_ok"], g))


if __name__ == "__main__":
    main()
