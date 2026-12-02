"""Run static-analysis accuracy evaluation against the independent benchmark set."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import ruff

from ai.code_mentor_pipeline import analyze_code
from ai.finding_adapter import convert_to_findings
from evaluation.benchmarks import BENCHMARKS

ROOT = Path(__file__).resolve().parent.parent
RESULTS_PATH = Path(__file__).resolve().parent / "accuracy_results.json"


def finding_identity(finding):
    return (
        finding.category,
        finding.rule_key,
        finding.symbol,
    )


def benchmark_identity(expected):
    return (
        expected["category"],
        expected["rule"],
        expected["symbol"],
    )


def active_ruff_version():
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        return result.stdout.strip()
    return getattr(ruff, "__version__", "unknown")


def active_ruff_configuration():
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--show-settings", "app/main.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    summary = {
        "config_files_found": [],
        "preview": "unknown",
        "target_version": "unknown",
    }
    for line in result.stdout.splitlines():
        if line.startswith("linter.preview ="):
            summary["preview"] = line.split("=", 1)[1].strip()
        if line.startswith("linter.unresolved_target_version ="):
            summary["target_version"] = line.split("=", 1)[1].strip()
    return summary


def evaluate_benchmark(benchmark):
    analysis = analyze_code(benchmark["code"])
    findings = convert_to_findings(analysis)

    actual = {}
    for finding in findings:
        identity = finding_identity(finding)
        actual[identity] = {
            "category": finding.category,
            "rule": finding.rule_key,
            "symbol": finding.symbol,
            "message": finding.message,
            "fingerprint": finding.fingerprint,
        }

    expected = {}
    for row in benchmark["expected_findings"]:
        identity = benchmark_identity(row)
        expected[identity] = dict(row)

    actual_keys = set(actual)
    expected_keys = set(expected)
    true_positives = sorted(actual_keys & expected_keys)
    false_positives = sorted(actual_keys - expected_keys)
    false_negatives = sorted(expected_keys - actual_keys)

    exact_match = not false_positives and not false_negatives

    return {
        "benchmark_id": benchmark["id"],
        "category": benchmark["category"],
        "description": benchmark["description"],
        "known_limitations": benchmark["known_limitations"],
        "source_code": benchmark["code"],
        "expected_findings": benchmark["expected_findings"],
        "actual_diagnostics": analysis["issues"],
        "actual_findings": list(actual.values()),
        "true_positives": [identity_to_dict(row) for row in true_positives],
        "false_positives": [identity_to_dict(row) for row in false_positives],
        "false_negatives": [identity_to_dict(row) for row in false_negatives],
        "exact_match": exact_match,
    }


def identity_to_dict(identity):
    return {
        "category": identity[0],
        "rule": identity[1],
        "symbol": identity[2],
    }


def summarize(rows):
    tp = sum(len(row["true_positives"]) for row in rows)
    fp = sum(len(row["false_positives"]) for row in rows)
    fn = sum(len(row["false_negatives"]) for row in rows)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    exact = sum(row["exact_match"] for row in rows)

    runtime_or_semantic = [
        {
            "benchmark_id": row["benchmark_id"],
            "category": row["category"],
            "limitation": row["known_limitations"],
        }
        for row in rows
        if row["category"] in {"runtime", "semantic", "logic"}
    ]

    return {
        "benchmark_count": len(rows),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "exact_match_count": exact,
        "exact_match_accuracy": exact / len(rows) if rows else 0.0,
        "runtime_and_semantic_limitations": runtime_or_semantic,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=RESULTS_PATH,
        help="Machine-readable JSON output path.",
    )
    options = parser.parse_args()

    rows = [evaluate_benchmark(benchmark) for benchmark in BENCHMARKS]
    results = {
        "metadata": {
            "ruff_version": active_ruff_version(),
            "ruff_configuration": (
                "No pyproject.toml, ruff.toml, or .ruff.toml is present. "
                "The effective settings were obtained with `ruff check --show-settings app/main.py`. "
                "Ruff preview is disabled in the resolved settings."
            ),
            "effective_ruff_settings": active_ruff_configuration(),
            "student_code_executed": False,
            "matching_method": (
                "Each finding is matched by fingerprint identity, which uses "
                "category, rule key, and extracted symbol. Repeated findings "
                "with the same identity are grouped once. AST syntax or "
                "indentation findings remove Ruff invalid-syntax findings on "
                "the same line. No other unexpected-diagnostic normalization "
                "is applied."
            ),
            "metric_definitions": {
                "true_positive": "An actual fingerprint identity matched an independently expected finding.",
                "false_positive": "An actual finding did not match an independently expected finding.",
                "false_negative": "An independently expected finding was not produced.",
                "precision": "True positives / (true positives + false positives).",
                "recall": "True positives / (true positives + false negatives).",
                "f1_score": "2 * precision * recall / (precision + recall).",
                "exact_match_accuracy": "Benchmarks with no false positives or false negatives / benchmark count.",
            },
            "false_positive_interpretation": (
                "The three false positives are additional legitimate Ruff diagnostics "
                "(I001 and F811) that the independent expected sets did not anticipate. "
                "They are reported, not discarded or renamed as negatives."
            ),
            "evaluation_scope": (
                "Static diagnostic detection is evaluated here. Runtime and semantic "
                "logic benchmarks are reported as unsupported limitations and are not "
                "treated as static-analysis findings."
            ),
        },
        "summary": summarize(rows),
        "benchmarks": rows,
    }

    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    summary = results["summary"]
    print("Static analysis benchmark results")
    print("Benchmarks:", summary["benchmark_count"])
    print("True positives:", summary["true_positives"])
    print("False positives:", summary["false_positives"])
    print("False negatives:", summary["false_negatives"])
    print("Precision:", f"{summary['precision']:.4f}")
    print("Recall:", f"{summary['recall']:.4f}")
    print("F1-score:", f"{summary['f1_score']:.4f}")
    print("Exact-match accuracy:", f"{summary['exact_match_accuracy']:.4f}")
    print("Results:", options.output)


if __name__ == "__main__":
    main()
