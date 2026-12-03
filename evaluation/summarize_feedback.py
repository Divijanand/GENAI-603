"""Summarize manually completed feedback-review CSV scores."""

import csv
import json
from pathlib import Path


EVALUATION_DIR = Path(__file__).resolve().parent
CSV_PATH = EVALUATION_DIR / "feedback_review.csv"
SUMMARY_PATH = EVALUATION_DIR / "feedback_summary.json"

CRITERIA = [
    ("technical_correctness", "technical_correctness"),
    ("beginner_friendly_clarity", "beginner_friendly_clarity"),
    ("relevance", "relevance"),
    ("progressive_hint_quality", "progressive_hint_quality"),
    ("educational_value", "educational_value"),
]


def to_score(row, column):
    text = row.get(column, "").strip()
    if not text:
        return None
    try:
        value = int(text)
    except ValueError:
        return None
    if value < 1 or value > 5:
        return None
    return value


def main():
    if not CSV_PATH.exists():
        raise SystemExit(f"Missing review CSV: {CSV_PATH}")

    with CSV_PATH.open("r", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    source_counts = {}
    source_summary = {}

    for row in rows:
        source = row.get("feedback_source", "uncertain").strip() or "uncertain"
        source_counts[source] = source_counts.get(source, 0) + 1

    for source in ("gemini", "fallback", "mocked", "uncertain"):
        source_rows = [
            row for row in rows
            if (row.get("feedback_source", "uncertain").strip() or "uncertain") == source
        ]
        criterion_averages = {}
        criterion_review_counts = {}
        complete_rows = []

        for label, column in CRITERIA:
            values = [
                score
                for row in source_rows
                if (score := to_score(row, column)) is not None
            ]
            criterion_review_counts[label] = len(values)
            criterion_averages[label] = (
                sum(values) / len(values) if values else None
            )

        for row in source_rows:
            scores = [to_score(row, column) for _, column in CRITERIA]
            if all(score is not None for score in scores):
                complete_rows.append(scores)

        overall_average = (
            sum(sum(scores) for scores in complete_rows)
            / (len(complete_rows) * 5)
            if complete_rows
            else None
        )
        quality_percentage = (
            overall_average / 5 * 100
            if overall_average is not None
            else None
        )
        source_summary[source] = {
            "entries": len(source_rows),
            "reviewed_entries": len(complete_rows),
            "unreviewed_entries": len(source_rows) - len(complete_rows),
            "criterion_review_counts": criterion_review_counts,
            "average_by_criterion": criterion_averages,
            "overall_average_score": overall_average,
            "overall_quality_percentage": quality_percentage,
        }

    summary = {
        "source_counts": source_counts,
        "by_source": source_summary,
        "method": (
            "Scores are calculated only from manually completed 1–5 integer CSV values. "
            "Gemini quality is reported separately from fallback, mocked, and uncertain feedback."
        ),
    }

    SUMMARY_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("Summary:", SUMMARY_PATH)


if __name__ == "__main__":
    main()
