"""Simulated learners. NOT a user study: no real students took part.

Each simulated student has a hidden weakness (one mistake type they make most),
a skill level and a taste for hints. They submit programs with known mistakes
through the real pipeline (AST, Ruff, tracker, hint service) and resubmit until
the mistakes are fixed. Because we know what was injected, we can check what
the tracker should say:

  dedup      a mistake seen again is never counted as new, checked against an
             independent record of which mistakes each session has already shown
  precision  each session has exactly the injected number of tracked mistakes
  ranking    the tracker's top mistake type matches the hidden weakness
  hints      hint level equals the number of hints asked, capped at 3
  closure    sessions where every mistake was fixed end with nothing open

Gemini is switched off (built-in fallback feedback), so this is free and the
same every run with the same seed.

    python benchmarks/simulated_learners.py --students 30
    python benchmarks/simulated_learners.py --seed-demo codementor.db   # demo data
"""
import argparse
import csv
import logging
import random
from collections import Counter
from datetime import datetime, timedelta, timezone

from common import RESULTS, ROOT, pct, save

import ai.llm_feedback
from ai.finding_adapter import convert_to_findings
from ai.submission_service import process_submission, request_session_hint
from database.repo_sqlite import SqliteRepo
from database.tracker import MistakeTracker

# Static analysis can only see these four mistake types, so the simulation
# covers them. (Logic and index bugs need tests or an LLM; see the QuixBugs run.)
NAMES = [("count", "cuont"), ("total", "totl"), ("score", "scor"),
         ("price", "pirce"), ("age", "agee"), ("name", "nmae")]
MODULES = ["os", "sys", "math", "random", "json"]
FUNCTIONS = ["greet", "add", "show", "run", "check"]


def snippet(kind, rng, used):
    """One mistake: (buggy text, fixed text). `used` keeps variants distinct."""
    pool = {"name": NAMES, "style": MODULES, "syntax": FUNCTIONS, "indentation": FUNCTIONS}[kind]
    choice = rng.choice([c for c in pool if c not in used] or pool)
    used.add(choice)
    if kind == "name":
        good, typo = choice
        return f"{good} = 5\nprint({typo})\n", f"{good} = 5\nprint({good})\n"
    if kind == "style":
        return f"import {choice}\n", ""  # imports stay at the top, so no E402
    if kind == "syntax":
        return (f"def {choice}(x)\n    return x\n", f"def {choice}(x):\n    return x\n")
    return f"def {choice}(x):\nreturn x\n", f"def {choice}(x):\n    return x\n"


def build_session(kinds, rng):
    used = set()
    ordered = sorted(kinds, key=lambda kind: kind != "style")  # imports go first
    return [(kind, *snippet(kind, rng, used)) for kind in ordered]


def pick_kinds(weakness, rng):
    kinds = ["name", "style", "syntax", "indentation"]
    weights = [0.6 if k == weakness else 0.4 / 3 for k in kinds]
    first = rng.choices(kinds, weights)[0]
    if first in ("syntax", "indentation"):
        return [first]  # one broken line stops the other checks, so keep it alone
    second = rng.choices(["name", "style"], [0.6 if weakness == k else 0.2 for k in ("name", "style")])[0]
    return [first] if rng.random() < 0.5 or second == first else [first, second]


def run_session(tracker, user_id, kinds, rng, skill, hint_taste, rows, student):
    snippets = build_session(kinds, rng)
    fixed = [False] * len(snippets)
    session = tracker.start_session(user_id, "simulated")
    seen, requests, checks = set(), Counter(), Counter()
    closed = False

    for attempt in range(1, 6):
        code = "".join(fix if done else bad for (_, bad, fix), done in zip(snippets, fixed))
        details = process_submission(user_id, session, code, tracker)
        outcome = details["submission"]

        # Independent record of what this session has already shown.
        found = {f.fingerprint for f in convert_to_findings(details["analysis"])}
        checks["attempts"] += 1
        checks["new_matches_independent_record"] += len(outcome.new) == len(found - seen)
        seen |= found
        rows.append({"student": student, "attempt": attempt, "issues_in_code": len(found),
                     "new": len(outcome.new), "repeated": len(outcome.repeated),
                     "resolved": len(outcome.resolved)})
        if all(fixed):
            closed = True  # this submission was the clean one
            break

        hints = 0
        for row in tracker.repo.open_issues(session):
            if rng.random() < hint_taste and requests[row["id"]] < 3:
                request_session_hint(tracker, user_id, session, row["id"], details)
                requests[row["id"]] += 1
                hints += 1
        chance = min(0.95, skill + 0.15 * hints)
        fixed = [done or rng.random() < chance for done in fixed]

    issues = tracker.repo.db.execute(
        "select id, hint_level, status, category from issues where session_id=?", (session,)).fetchall()
    checks["sessions"] += 1
    checks["issue_count_matches_injected"] += len(issues) == len(snippets)
    checks["issue_count_matches_distinct_seen"] += len(issues) == len(seen)
    checks["injected"] += len(snippets)
    for kind, _, _ in snippets:
        checks[f"injected_{kind}"] += 1
    for issue in issues:
        checks[f"tracked_{issue['category']}"] += 1
    checks["tracked"] += len(issues)
    checks["hint_levels_correct"] += sum(i["hint_level"] == min(requests[i["id"]], 3) for i in issues)
    checks["issues"] += len(issues)
    if closed:
        checks["fully_fixed_sessions"] += 1
        checks["fully_fixed_nothing_open"] += not tracker.repo.open_issues(session)
    return session, checks


def simulate(tracker, user_id, weakness, sessions, rng, rows):
    skill, hint_taste = rng.uniform(0.3, 0.7), rng.uniform(0.2, 0.8)
    totals, session_ids = Counter(), []
    for _ in range(sessions):
        session, checks = run_session(tracker, user_id, pick_kinds(weakness, rng), rng,
                                      skill, hint_taste, rows, user_id)
        totals.update(checks)
        session_ids.append(session)
    return totals, session_ids


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--students", type=int, default=30)
    parser.add_argument("--sessions", type=int, default=8)
    parser.add_argument("--seed", type=int, default=603)
    parser.add_argument("--seed-demo", metavar="DB", help="fill DB with history for local-user")
    options = parser.parse_args()
    rng = random.Random(options.seed)

    logging.getLogger("ai.llm_feedback").setLevel(logging.ERROR)
    ai.llm_feedback.request_gemini = lambda prompt: (_ for _ in ()).throw(KeyError("off"))

    if options.seed_demo:
        tracker = MistakeTracker(SqliteRepo(options.seed_demo))
        existing = tracker.repo.db.execute(
            "select count(*) from sessions where user_id='local-user'").fetchone()[0]
        if existing:
            raise SystemExit("local-user already has history in that database; use a new file.")
        rows = []
        _, ids = simulate(tracker, "local-user", "name", 10, rng, rows)
        # Spread the history over the last two weeks so the daily chart has a shape.
        today = datetime.now(timezone.utc)
        for i, session in enumerate(ids):
            when = (today - timedelta(days=13 - round(i * 13 / max(len(ids) - 1, 1)))).isoformat()
            tracker.repo.db.execute("update issues set created_at=? where session_id=?", (when, session))
        tracker.repo.db.commit()
        print(f"wrote {len(ids)} simulated sessions for local-user to {options.seed_demo}")
        return

    tracker = MistakeTracker(SqliteRepo(":memory:"))
    rows, totals, top1, top2, weaknesses = [], Counter(), 0, 0, ["name", "style", "syntax", "indentation"]
    for number in range(options.students):
        user, weakness = f"student-{number:02d}", weaknesses[number % 4]
        counts, _ = simulate(tracker, user, weakness, options.sessions, rng, rows)
        totals.update(counts)
        ranking = [t["category"] for t in tracker.top_mistakes(user, 2)]
        top1 += ranking[:1] == [weakness]
        top2 += weakness in ranking

    n = options.students
    summary = {
        "students": n, "sessions": totals["sessions"], "submissions": totals["attempts"],
        "mistakes_injected": totals["injected"], "mistakes_tracked": totals["tracked"],
        "dedup_correct_submissions": totals["new_matches_independent_record"],
        "sessions_tracked_equals_injected": totals["issue_count_matches_injected"],
        "sessions_tracked_equals_distinct_seen": totals["issue_count_matches_distinct_seen"],
        "top1_matches_weakness": top1, "top2_contains_weakness": top2,
        "hint_levels_correct": totals["hint_levels_correct"], "issues": totals["issues"],
        "fully_fixed_sessions": totals["fully_fixed_sessions"],
        "fully_fixed_nothing_open": totals["fully_fixed_nothing_open"],
        "by_type": {k: {"injected": totals[f"injected_{k}"], "tracked": totals[f"tracked_{k}"]}
                    for k in ("name", "style", "syntax", "indentation")},
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / "simulated_learners.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"saved {(RESULTS / 'simulated_learners.csv').relative_to(ROOT)}")
    save("simulated_learners.json", {"seed": options.seed, "summary": summary})

    s = summary
    print(f"\nSimulated learners (seed {options.seed}): {n} students, {s['sessions']} sessions, "
          f"{s['submissions']} submissions. NOT real users.")
    print("dedup: new-mistake count matches independent record", pct(s["dedup_correct_submissions"], s["submissions"]))
    print("precision: tracked == injected per session         ", pct(s["sessions_tracked_equals_injected"], s["sessions"]))
    print("           (tracked == distinct findings seen)     ", pct(s["sessions_tracked_equals_distinct_seen"], s["sessions"]))
    print("ranking: top mistake type is the hidden weakness   ", pct(top1, n))
    print("         weakness within top two                   ", pct(top2, n))
    print("hints: level == hints asked (cap 3)                ", pct(s["hint_levels_correct"], s["issues"]))
    for kind, c in s["by_type"].items():
        print(f"           {kind}: {c['injected']} injected, {c['tracked']} tracked")
    print("closure: fixed sessions end with nothing open      ", pct(s["fully_fixed_nothing_open"], s["fully_fixed_sessions"]))


if __name__ == "__main__":
    main()
