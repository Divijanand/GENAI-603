"""BugsInPy: real bugs from large projects, shown to CodeMentor one function at a time.

For a seeded sample of bugs whose fix sits inside one function that fits the app's
limit, it downloads the buggy source file from the project's GitHub, then asks:
  - do the static checks report anything on a changed line?
  - does "Check my logic" flag the buggy function, and does its hint describe the
    same defect as the real fix (judged by a second Gemini call)?
  - does it also flag the fixed function? (a false alarm)

    python benchmarks/bugsinpy_eval.py path/to/BugsInPy path/to/download-cache

Project code is only read, never run (their dependencies are not installed).
"""
import argparse
import ast
import random
import re
import textwrap
from pathlib import Path

import httpx
from common import ask_json, parallel, pct, save, use_gemini_key

from ai.code_mentor_pipeline import analyze_code
from app.logic_check import MAX_CODE_CHARS, build_prompt, parse_reply
from app.practice import ask_gemini

HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@")


def info(path):
    return dict(re.findall(r'^(\w+)="([^"]*)"', path.read_text(encoding="utf-8"), re.MULTILINE))


def parse_patch(text):
    """[(file, [(old_start, hunk lines)])] for a unified diff."""
    files, hunks, current = [], None, None
    for line in text.splitlines():
        if line.startswith("diff --git"):
            hunks, current = [], None
            files.append((line.split(" b/")[-1], hunks))
        elif match := HUNK.match(line):
            current = []
            hunks.append((int(match.group(1)), current))
        elif current is not None and line[:1] in (" ", "+", "-"):
            current.append(line)
        elif current is not None and line == "":
            current.append(" ")
    return files


def apply(source, hunks):
    """The fixed file, plus the old line numbers that the fix touches."""
    old, new, changed, position = source.splitlines(), [], set(), 0
    for start, lines in hunks:
        begin = max(start - 1, 0)
        new += old[position:begin]
        position = begin
        for line in lines:
            tag, text = line[0], line[1:]
            if tag == "+":
                new.append(text)
                changed.add(position + 1)
            elif position < len(old):
                if old[position].rstrip() != text.rstrip():
                    raise ValueError("patch does not match the file")
                if tag == " ":
                    new.append(old[position])
                else:
                    changed.add(position + 1)
                position += 1
    return "\n".join(new + old[position:]) + "\n", changed


def functions(tree, prefix=""):
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef):
            yield from functions(node, prefix + node.name + ".")


def cut(source, node):
    first = min([node.lineno] + [d.lineno for d in node.decorator_list])
    return textwrap.dedent("\n".join(source.splitlines()[first - 1:node.end_lineno])) + "\n"


def prepare(root, cache, project, number):
    """One usable bug, or None: single file, single function, small enough."""
    folder = root / "projects" / project / "bugs" / number
    patch = parse_patch((folder / "bug_patch.txt").read_text(encoding="utf-8", errors="replace"))
    patch = [(f, h) for f, h in patch if f.endswith(".py") and "test" not in f]
    if len(patch) != 1:
        return None
    path, hunks = patch[0]
    repo = info(root / "projects" / project / "project.info")["github_url"].rstrip("/")
    commit = info(folder / "bug.info")["buggy_commit_id"]
    local = cache / project / number / Path(path).name
    if not local.exists():
        url = f"{repo.replace('github.com', 'raw.githubusercontent.com')}/{commit}/{path}"
        try:
            reply = httpx.get(url, timeout=30, follow_redirects=True)
            reply.raise_for_status()
        except httpx.HTTPError:
            return None
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(reply.content)
    source = local.read_text(encoding="utf-8", errors="replace")
    try:
        fixed, changed = apply(source, hunks)
        before, after = dict(functions(ast.parse(source))), dict(functions(ast.parse(fixed)))
    except (ValueError, SyntaxError):
        return None
    touched = {name for name, node in before.items()
               if any(node.lineno <= line <= node.end_lineno for line in changed)}
    if len(touched) != 1:
        return None
    [name] = touched
    node = before[name]
    if name not in after or not all(node.lineno <= n <= node.end_lineno + 1 for n in changed):
        return None
    buggy, good = cut(source, node), cut(fixed, after[name])
    if buggy == good or max(len(buggy), len(good)) > MAX_CODE_CHARS:
        return None
    return {"project": project, "bug": number, "function": name, "file": path,
            "source": source, "changed": sorted(changed), "buggy": buggy, "fixed": good}


def sample(root, cache, size, per_project):
    rng = random.Random(603)
    pools = {}
    for project in sorted(p.name for p in (root / "projects").iterdir() if p.is_dir()):
        bugs = (root / "projects" / project / "bugs").iterdir()
        numbers = sorted((p.name for p in bugs if p.name.isdigit()), key=int)
        rng.shuffle(numbers)
        pools[project] = numbers
    chosen, taken = [], dict.fromkeys(pools, 0)
    while len(chosen) < size and any(pools[p] and taken[p] < per_project for p in pools):
        for project in pools:
            if len(chosen) >= size or taken[project] >= per_project:
                continue
            while pools[project]:
                bug = prepare(root, cache, project, pools[project].pop())
                if bug:
                    chosen.append(bug)
                    taken[project] += 1
                    break
    return chosen


def evaluate(bug):
    row = {k: bug[k] for k in ("project", "bug", "function", "file")}
    static = analyze_code(bug["source"])["issues"]
    row["static_on_changed_line"] = any(i["line"] in bug["changed"] for i in static)
    try:
        flagged = parse_reply(ask_gemini(build_prompt(bug["buggy"], "")))
        row["flagged"] = flagged["problem_found"]
        row["flagged_fixed"] = parse_reply(
            ask_gemini(build_prompt(bug["fixed"], "")))["problem_found"]
        row["same_defect"] = False
        if flagged["problem_found"]:
            hints = "\n".join(flagged["hints"])
            verdict = ask_json(f"""A function had a bug. This is the real fix:

BEFORE
```python
{bug['buggy']}
```
AFTER
```python
{bug['fixed']}
```

A tutor that saw only BEFORE said:
{hints}

Is the tutor describing the same defect that the real fix repairs? A different
or generic concern is not the same defect.
Return JSON only: {{"same": true or false}}""")
            row["same_defect"] = bool(isinstance(verdict, dict) and verdict.get("same") is True)
            row["hint2"] = flagged["hints"][1]
    except Exception as error:  # one bad reply must not stop the run
        row["error"] = type(error).__name__
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bugsinpy", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--size", type=int, default=40)
    parser.add_argument("--per-project", type=int, default=4)
    args = parser.parse_args()
    bugs = sample(args.bugsinpy.resolve(), args.cache.resolve(), args.size, args.per_project)
    print("sampled", len(bugs), "bugs from", len({b['project'] for b in bugs}), "projects")
    use_gemini_key()
    rows = parallel(evaluate, bugs, workers=6)
    good = [r for r in rows if "error" not in r]
    summary = {
        "sampled": len(rows), "projects": len({r["project"] for r in rows}),
        "errors": len(rows) - len(good),
        "static_on_changed_line": sum(r["static_on_changed_line"] for r in good),
        "logic_flagged_buggy": sum(r["flagged"] for r in good),
        "logic_same_defect": sum(r["same_defect"] for r in good),
        "logic_flagged_fixed": sum(r["flagged_fixed"] for r in good),
    }
    save("bugsinpy.json", {"summary": summary, "rows": rows})
    n = len(good)
    print("static finding on a changed line:", pct(summary["static_on_changed_line"], n))
    print("logic check flagged the buggy function:", pct(summary["logic_flagged_buggy"], n))
    print("...and described the real defect:", pct(summary["logic_same_defect"], n))
    print("logic check flagged the FIXED function:", pct(summary["logic_flagged_fixed"], n))
    print("errors:", summary["errors"])


if __name__ == "__main__":
    main()
