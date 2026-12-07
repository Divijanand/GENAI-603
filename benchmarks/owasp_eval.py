"""OWASP Benchmark for Python: can anything here spot security holes?

Three scanners on the same files:
  codementor  the app's own checks (it has no security rules; this shows that)
  ruff-s      Ruff's flake8-bandit security rules, not used by the app
  gemini      a plain "find the vulnerability" question on a sample, not an app feature

A case counts as flagged only if the scanner names the case's own weakness.
Score is the OWASP one: true positive rate minus false positive rate, averaged
over the categories (0 = no better than guessing, 100 = perfect).

    python benchmarks/owasp_eval.py path/to/BenchmarkPython

The benchmark code is only read, never run.
"""
import argparse
import csv
import json
import random
import re
import subprocess
import sys
from pathlib import Path

from common import ask_json, parallel, save, use_gemini_key

from ai.code_mentor_pipeline import RUFF_RULES
from ai.beginner_checks import beginner_checks

# Which flake8-bandit rules speak to which OWASP category. None exist for the rest.
RUFF_S = {
    "cmdi": ("S602", "S603", "S604", "S605", "S606", "S607", "S609"),
    "codeinj": ("S102", "S307"),
    "deserialization": ("S301", "S302", "S403", "S506"),
    "hash": ("S324", "S303"),
    "sqli": ("S608",),
    "weakrand": ("S311",),
    "xss": ("S701", "S704"),
    "xxe": ("S313", "S314", "S315", "S316", "S317", "S318", "S319", "S320"),
}
NAMES = {
    "cmdi": "command injection", "codeinj": "code injection",
    "deserialization": "unsafe deserialization", "hash": "weak hash algorithm",
    "ldapi": "LDAP injection", "pathtraver": "path traversal", "redirect": "open redirect",
    "securecookie": "cookie without the secure flag", "sqli": "SQL injection",
    "trustbound": "trust boundary violation (untrusted data stored in the session)",
    "weakrand": "weak randomness", "xpathi": "XPath injection",
    "xss": "cross-site scripting", "xxe": "XML external entity",
}


def load(root):
    with open(root / "expectedresults-0.1.csv", encoding="utf-8") as handle:
        rows = [r for r in csv.reader(handle) if r and not r[0].startswith("#")]
    return [{"name": r[0], "category": r[1], "real": r[2] == "true"} for r in rows]


def anonymise(code):
    """Remove the header and every name that gives the answer away."""
    code = re.sub(r"\A\s*'''.*?'''", "", code, flags=re.DOTALL)
    code = re.sub(r"/benchmark/[a-z]+-\d+/", "/page/", code)
    code = re.sub(r"web/[a-z]+-\d+/", "web/", code)
    return re.sub(r"BenchmarkTest\d+", "Page", code)


def ruff(folder, rules):
    """{file stem: set of rule codes} from one Ruff run over the folder."""
    done = subprocess.run(
        [sys.executable, "-m", "ruff", "check", str(folder), "--isolated", "--no-cache",
         "--select", rules, "--output-format", "json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    found = {}
    for item in json.loads(done.stdout):
        found.setdefault(Path(item["filename"]).stem, set()).add(item["code"])
    return found


def score(cases, flagged):
    """Per category and overall: true/false positive rates and the OWASP score."""
    table = {}
    for category in sorted({c["category"] for c in cases}):
        rates = []
        for real in (True, False):
            group = [c for c in cases if c["category"] == category and c["real"] is real]
            rates.append(sum(flagged[c["name"]] for c in group) / len(group) if group else 0.0)
        table[category] = {"tpr": round(rates[0], 3), "fpr": round(rates[1], 3)}
    mean = lambda key: sum(row[key] for row in table.values()) / len(table)  # noqa: E731
    return {"score": round(100 * (mean("tpr") - mean("fpr")), 1),
            "tpr": round(mean("tpr"), 3), "fpr": round(mean("fpr"), 3), "categories": table}


def ask_gemini_about(args):
    root, case = args
    code = anonymise((root / "testcode" / f"{case['name']}.py").read_text(encoding="utf-8"))
    kinds = "\n".join(f"- {key}: {text}" for key, text in NAMES.items())
    reply = ask_json(f"""Review this Flask request handler for exploitable security weaknesses.
Many handlers are safe because the user's input never reaches the dangerous call.
Report only weaknesses that are really present.

Possible kinds:
{kinds}

```python
{code}
```

Return JSON only: {{"found": ["kind keys that apply, or empty"]}}""")
    found = reply.get("found") if isinstance(reply, dict) else None
    return case["name"], (case["category"] in found) if isinstance(found, list) else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("--per-label", type=int, default=4,
                        help="Gemini sample: vulnerable and safe files per category")
    args = parser.parse_args()
    root = args.benchmark.resolve()
    cases = load(root)
    folder = root / "testcode"

    ours = ruff(folder, RUFF_RULES)
    custom = {c["name"]: beginner_checks((folder / f"{c['name']}.py").read_text(encoding="utf-8"))
              for c in cases}
    any_finding = sum(bool(ours.get(c["name"]) or custom[c["name"]]) for c in cases)
    security = ruff(folder, "S")
    results = {
        "cases": len(cases),
        "codementor": {**score(cases, {c["name"]: False for c in cases}),
                       "files_with_any_finding": any_finding},
        "ruff_s": score(cases, {
            c["name"]: bool(security.get(c["name"], set()) & set(RUFF_S.get(c["category"], ())))
            for c in cases}),
    }

    rng = random.Random(603)
    sample = []
    for category in sorted({c["category"] for c in cases}):
        for real in (True, False):
            group = [c for c in cases if c["category"] == category and c["real"] is real]
            sample += rng.sample(group, min(args.per_label, len(group)))
    use_gemini_key()
    answers = dict(parallel(ask_gemini_about, [(root, c) for c in sample], workers=6))
    answered = [c for c in sample if answers[c["name"]] is not None]
    results["gemini_sample"] = {**score(answered, answers), "cases": len(answered),
                                "unusable_replies": len(sample) - len(answered)}
    results["ruff_s_same_sample"] = score(answered, {
        c["name"]: bool(security.get(c["name"], set()) & set(RUFF_S.get(c["category"], ())))
        for c in answered})
    save("owasp.json", results)
    print("files:", len(cases), "| CodeMentor: any finding in", any_finding)
    for key in ("codementor", "ruff_s", "ruff_s_same_sample", "gemini_sample"):
        r = results[key]
        print(f"{key:20} score {r['score']:6}  true positive {r['tpr']:.0%}  "
              f"false positive {r['fpr']:.0%}  {r.get('cases', '')}")
    for category, row in results["gemini_sample"]["categories"].items():
        print(f"  gemini {category:16} tpr {row['tpr']:.0%} fpr {row['fpr']:.0%}")


if __name__ == "__main__":
    main()
