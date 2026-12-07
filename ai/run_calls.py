"""Run a student's functions on example calls, to check the AI tutor's claims.

Only plain JSON values from the model are passed in; no model-written code runs.
The student's code does run, in a temporary folder with a time limit, without API
keys and behind database/guard.py (no network or outside files). Not a sandbox.
"""
import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from database.exercises import GUARD, _env_without_secrets

RUNNER = '''
import copy, json, math, os
calls = json.load(open("calls.json", encoding="utf-8"))
results = []

def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b)
    if isinstance(a, (list, tuple)):
        return (isinstance(b, list) and len(a) == len(b)
                and all(same(x, y) for x, y in zip(a, b)))
    return a == b

def save(call, ok, got):
    results.append({"index": call, "ok": ok, "got": got[:200]})
    json.dump(results, open("results.json", "w", encoding="utf-8"))

try:
    import guard
    guard.install(os.getcwd())
    import solution
except BaseException as error:
    save(0, False, f"stopped with {type(error).__name__}: {error}")
else:
    for number, call in enumerate(calls):
        try:
            got = getattr(solution, call["function"])(*copy.deepcopy(call["args"]))
            save(number, same(got, call["expected"]), repr(got))
        except BaseException as error:
            save(number, False, f"raised {type(error).__name__}: {error}")
'''


def run_calls(code, calls, timeout=5.0):
    """One result per call: {call, expected, got, ok}. Empty if nothing can be run."""
    defined = {node.name for node in ast.parse(code).body
               if isinstance(node, ast.FunctionDef)}
    calls = [c for c in calls if c["function"] in defined]
    if not calls:
        return []
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "solution.py").write_text(code, encoding="utf-8")
        Path(folder, "calls.json").write_text(json.dumps(calls), encoding="utf-8")
        Path(folder, "run.py").write_text(RUNNER, encoding="utf-8")
        Path(folder, "guard.py").write_text(GUARD.read_text(encoding="utf-8"), encoding="utf-8")
        timed_out = False
        try:
            subprocess.run([sys.executable, "run.py"], cwd=folder, timeout=timeout,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, env=_env_without_secrets())
        except subprocess.TimeoutExpired:
            timed_out = True
        try:
            done = json.loads(Path(folder, "results.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            done = []
    if timed_out and len(done) < len(calls):  # the call after the last finished one hung
        done.append({"index": len(done), "ok": False,
                     "got": f"still running after {timeout:g} seconds (endless loop?)"})
    results = []
    for row in done:
        call = calls[row["index"]]
        arguments = ", ".join(repr(a) for a in call["args"])
        results.append({"call": f"{call['function']}({arguments})",
                        "expected": repr(call["expected"]),
                        "got": row["got"], "ok": row["ok"],
                        "typical": call.get("typical") is not False})
    return results
