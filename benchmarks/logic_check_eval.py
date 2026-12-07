"""Does "Check my logic" find real bugs, and does it cry wolf on correct code?

Uses the app's own prompt, reply parser and code runner on every QuixBugs
program, buggy and corrected.

    python benchmarks/logic_check_eval.py path/to/QuixBugs

Run it only on code you trust: it executes the benchmark programs.
"""
import argparse
from pathlib import Path

from common import parallel, pct, save, use_gemini_key

from ai.run_calls import run_calls
from app.logic_check import MAX_CODE_CHARS, build_prompt, parse_reply, verdict
from app.practice import ask_gemini


def check(args):
    path, buggy = args
    code = path.read_text(encoding="utf-8")[:MAX_CODE_CHARS]
    row = {"program": path.stem, "buggy": buggy}
    try:
        reply = parse_reply(ask_gemini(build_prompt(code, "")))
        runs = run_calls(code, reply["calls"])
    except Exception as error:  # one bad reply must not stop the whole run
        row["error"] = type(error).__name__
        return row
    if runs and runs[0]["got"].startswith("stopped with"):
        runs = []  # needs a helper file the app would not have either
    row.update(level=verdict(runs, reply["problem_found"]))
    row.update(model_flagged=reply["problem_found"], calls_run=len(runs),
               calls_failed=sum(not r["ok"] for r in runs))
    return row


def summarize(rows):
    good = [r for r in rows if "error" not in r]
    out = {"errors": len(rows) - len(good)}
    for name, buggy in (("buggy", True), ("correct", False)):
        part = [r for r in good if r["buggy"] is buggy]
        out[name] = {
            "programs": len(part),
            "levels": {k: sum(r["level"] == k for r in part)
                       for k in ("bug", "edge", "doubtful", "unproven", "clean")},
            "model_flagged": sum(r["model_flagged"] for r in part),
            "runnable": sum(r["calls_run"] > 0 for r in part),
            "a_call_failed": sum(r["calls_failed"] > 0 for r in part),
        }
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("quixbugs", type=Path)
    root = parser.parse_args().quixbugs.resolve()
    use_gemini_key()
    jobs = []
    for path in sorted((root / "python_programs").glob("*.py")):
        fixed = root / "correct_python_programs" / path.name
        if not path.stem.endswith("_test") and fixed.exists() and path.stem != "node":
            jobs += [(path, True), (fixed, False)]
    rows = parallel(check, jobs, workers=6)
    summary = summarize(rows)
    save("logic_check.json", {"summary": summary, "rows": rows})
    for name in ("buggy", "correct"):
        s = summary[name]
        print(f"{name}: levels {s['levels']}")
        print(f"{name}: model flagged {pct(s['model_flagged'], s['programs'])}; "
              f"ran {s['runnable']}, a call failed in {pct(s['a_call_failed'], s['runnable'])}")
    print("errors:", summary["errors"])


if __name__ == "__main__":
    main()
