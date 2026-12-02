"""Collect feedback through the existing production submission workflow.

Synthetic benchmark source is processed by process_submission(). Live modes
call the existing generate_feedback() and request_gemini() implementation.
No separate prompt or Gemini client is implemented here.
"""

import argparse
import csv
import json
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import ai.llm_feedback as llm_feedback
import ai.submission_service as submission_service
from ai.fallback_feedback import generate_fallback_feedback
from ai.llm_feedback import validate_feedback
from database.repo_sqlite import SqliteRepo
from database.tracker import MistakeTracker
from evaluation.feedback_benchmarks import FEEDBACK_BENCHMARKS


EVALUATION_DIR = Path(__file__).resolve().parent
CSV_PATH = EVALUATION_DIR / "feedback_review.csv"
TRIAL_JSON_PATH = EVALUATION_DIR / "feedback_trial_results.json"
MOCK_JSON_PATH = EVALUATION_DIR / "mock_feedback_results.json"

FIELD_NAMES = [
    "benchmark_id",
    "collection",
    "student_code",
    "error_category",
    "rule",
    "symbol",
    "explanation",
    "hint_1",
    "hint_2",
    "hint_3",
    "feedback_source",
    "technical_correctness",
    "beginner_friendly_clarity",
    "relevance",
    "progressive_hint_quality",
    "educational_value",
    "reviewer_notes",
]


def entry_key(entry):
    return (
        entry["rule"],
        entry["symbol"],
        entry["explanation"],
        entry["hints"]["1"],
        entry["hints"]["2"],
        entry["hints"]["3"],
    )


def result_entry_key(rule, symbol, explanation, hints):
    return (
        rule,
        symbol,
        explanation,
        hints["1"],
        hints["2"],
        hints["3"],
    )


def read_existing_keys(path):
    if not path.exists():
        return set()
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return {
            (
                row.get("benchmark_id", ""),
                row.get("collection", ""),
                row.get("rule", ""),
                row.get("symbol", ""),
            )
            for row in reader
        }


def append_rows(path, rows):
    existing = read_existing_keys(path)
    new_rows = []
    seen = set(existing)
    for row in rows:
        key = (
            row["benchmark_id"],
            row["collection"],
            row["rule"],
            row["symbol"],
        )
        if key not in seen:
            new_rows.append(row)
            seen.add(key)
    if not new_rows:
        return 0
    write_header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELD_NAMES)
        if write_header:
            writer.writeheader()
        writer.writerows(new_rows)
    return len(new_rows)


def collect_with_existing_workflow(benchmark, collection, mode):
    repo = SqliteRepo()
    tracker = MistakeTracker(repo)
    user_id = "evaluation_student"
    session_id = tracker.start_session(user_id, "Synthetic Gemini evaluation")

    instrumentation = {
        "request_gemini_called": False,
        "request_gemini_raw_responses": [],
        "request_gemini_errors": [],
        "gemini_raw_responses_passed_validation": [],
        "gemini_valid_entry_keys": set(),
        "fallback_entry_keys": set(),
        "mock_entry_keys": set(),
        "final_feedback_passed_validation": False,
    }

    original_request_gemini = llm_feedback.request_gemini
    original_llm_fallback = llm_feedback.generate_fallback_feedback
    original_submission_fallback = submission_service.generate_fallback_feedback
    original_generate_feedback = submission_service.generate_feedback

    def instrumented_request_gemini(prompt):
        instrumentation["request_gemini_called"] = True
        try:
            raw = original_request_gemini(prompt)
            instrumentation["request_gemini_raw_responses"].append(raw)
            return raw
        except Exception as error:
            instrumentation["request_gemini_errors"].append(
                f"{type(error).__name__}: {str(error)}"
            )
            raise

    def instrumented_llm_fallback(analysis):
        fallback = original_llm_fallback(analysis)
        for entry in fallback["feedback"]:
            instrumentation["fallback_entry_keys"].add(entry_key(entry))
        return fallback

    def instrumented_submission_fallback(analysis):
        fallback = original_submission_fallback(analysis)
        for entry in fallback["feedback"]:
            instrumentation["fallback_entry_keys"].add(entry_key(entry))
        return fallback

    def mock_generate_feedback(user_code, analysis):
        fallback = original_llm_fallback(analysis)
        for entry in fallback["feedback"]:
            instrumentation["mock_entry_keys"].add(entry_key(entry))
        return fallback

    def instrumented_generate_feedback(user_code, analysis):
        if mode == "mock-trial":
            raw_result = mock_generate_feedback(user_code, analysis)
        else:
            raw_result = original_generate_feedback(user_code, analysis)
        try:
            instrumentation["final_feedback_passed_validation"] = validate_feedback(
                analysis, raw_result
            )
        except Exception:
            instrumentation["final_feedback_passed_validation"] = False

        if isinstance(raw_result, dict):
            for entry in raw_result.get("feedback", []):
                if entry.get("rule") and entry.get("symbol") is not None:
                    try:
                        key = entry_key(entry)
                        parsed_raw_responses = instrumentation[
                            "request_gemini_raw_responses"
                        ]
                        for raw_response in parsed_raw_responses:
                            try:
                                parsed = json.loads(raw_response)
                            except Exception:
                                continue
                            if validate_feedback(analysis, parsed):
                                instrumentation[
                                    "gemini_raw_responses_passed_validation"
                                ].append(True)
                                if entry in parsed.get("feedback", []):
                                    instrumentation[
                                        "gemini_valid_entry_keys"
                                    ].add(key)
                    except Exception:
                        continue
        return raw_result

    context = nullcontext()
    if mode != "mock-trial":
        patches = [
            patch(
                "ai.llm_feedback.request_gemini",
                side_effect=instrumented_request_gemini,
            ),
            patch(
                "ai.llm_feedback.generate_fallback_feedback",
                side_effect=instrumented_llm_fallback,
            ),
            patch(
                "ai.submission_service.generate_fallback_feedback",
                side_effect=instrumented_submission_fallback,
            ),
        ]
        context = _CombinedPatch(patches)

    with context:
        with patch(
            "ai.submission_service.generate_feedback",
            side_effect=instrumented_generate_feedback,
        ):
            result = submission_service.process_submission(
                user_id,
                session_id,
                benchmark["code"],
                tracker,
            )

    rows = []
    seen_fingerprints = set()
    for finding in result["findings"]:
        fingerprint = finding.fingerprint
        if fingerprint in seen_fingerprints:
            continue
        seen_fingerprints.add(fingerprint)

        stored = tracker.repo.find_issue(session_id, fingerprint)
        if stored is None:
            continue
        entry = result["feedback_by_issue"].get(stored["id"])
        if entry is None:
            continue

        key = result_entry_key(
            entry["rule"],
            entry["symbol"],
            entry["explanation"],
            entry["hints"],
        )
        if mode == "mock-trial" and key in instrumentation["mock_entry_keys"]:
            source = "mocked"
        elif key in instrumentation["fallback_entry_keys"]:
            source = "fallback"
        elif key in instrumentation["gemini_valid_entry_keys"]:
            source = "gemini"
        else:
            source = "uncertain"

        rows.append({
            "benchmark_id": benchmark["id"],
            "collection": collection,
            "student_code": benchmark["code"],
            "error_category": finding.category,
            "rule": finding.rule_key,
            "symbol": finding.symbol,
            "explanation": entry["explanation"],
            "hint_1": entry["hints"]["1"],
            "hint_2": entry["hints"]["2"],
            "hint_3": entry["hints"]["3"],
            "feedback_source": source,
            "technical_correctness": "",
            "beginner_friendly_clarity": "",
            "relevance": "",
            "progressive_hint_quality": "",
            "educational_value": "",
            "reviewer_notes": "",
        })

    record = {
        "benchmark_id": benchmark["id"],
        "description": benchmark["description"],
        "student_code": benchmark["code"],
        "analysis": result["analysis"],
        "submission": {
            "attempt_no": result["submission"].attempt_no,
            "new": result["submission"].new,
            "repeated": result["submission"].repeated,
            "resolved": result["submission"].resolved,
        },
        "instrumentation": {
            "request_gemini_called": instrumentation["request_gemini_called"],
            "request_gemini_raw_responses": instrumentation[
                "request_gemini_raw_responses"
            ],
            "request_gemini_errors": instrumentation["request_gemini_errors"],
            "gemini_raw_responses_passed_validation": len(
                instrumentation["gemini_raw_responses_passed_validation"]
            ),
            "final_feedback_passed_validation": instrumentation[
                "final_feedback_passed_validation"
            ],
        },
        "feedback": rows,
    }
    repo.db.close()
    return record


class _CombinedPatch:
    def __init__(self, patches):
        self.patches = patches

    def __enter__(self):
        for item in self.patches:
            item.start()

    def __exit__(self, exc_type, exc_value, traceback):
        for item in reversed(self.patches):
            item.stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=["live-trial", "live-full", "mock-trial"],
        default="mock-trial",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum feedback benchmark count. live-full defaults to all 30.",
    )
    parser.add_argument("--ids", nargs="*", default=None)
    parser.add_argument("--output", type=Path, default=CSV_PATH)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace the output CSV. Disabled by default.",
    )
    options = parser.parse_args()

    if options.overwrite:
        raise SystemExit("--overwrite is disabled; existing scores are preserved.")

    if options.ids:
        benchmarks = [
            row for row in FEEDBACK_BENCHMARKS if row["id"] in set(options.ids)
        ]
    elif options.mode == "live-trial":
        benchmarks = FEEDBACK_BENCHMARKS[:3]
    elif options.mode == "live-full":
        benchmarks = FEEDBACK_BENCHMARKS
        if options.limit is not None:
            benchmarks = benchmarks[: options.limit]
    elif options.limit is not None:
        benchmarks = FEEDBACK_BENCHMARKS[: options.limit]
    else:
        benchmarks = FEEDBACK_BENCHMARKS[:3]

    collection = options.mode
    records = []
    rows = []
    for benchmark in benchmarks:
        record = collect_with_existing_workflow(benchmark, collection, options.mode)
        records.append(record)
        rows.extend(record["feedback"])

    if options.mode == "live-full":
        appended = append_rows(options.output, rows)
        print("New CSV rows:", appended)
    elif options.mode == "live-trial":
        appended = 0
        print("Trial-only CSV rows: 0")
    else:
        appended = 0
        MOCK_JSON_PATH.write_text(
            json.dumps({"collection": "mock-trial", "benchmarks": records}, indent=2),
            encoding="utf-8",
        )
        print("Mock results:", MOCK_JSON_PATH)

    if options.mode == "live-trial":
        TRIAL_JSON_PATH.write_text(
            json.dumps(
                {"collection": "live-trial", "benchmarks": records},
                indent=2,
            ),
            encoding="utf-8",
        )
        print("Trial details:", TRIAL_JSON_PATH)

    source_counts = {}
    for row in rows:
        source = row["feedback_source"]
        source_counts[source] = source_counts.get(source, 0) + 1

    print("Collection mode:", options.mode)
    print("Benchmarks processed:", len(benchmarks))
    print("Feedback entries:", len(rows))
    print("Source counts:", json.dumps(source_counts, sort_keys=True))
    print("CSV:", options.output)


if __name__ == "__main__":
    main()
