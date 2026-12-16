"""Compare multiple configurations on the same development questions."""

import argparse
import json
import statistics
import subprocess
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from evals.review import ReviewLabel, load_run, write_json


def compare(reports: list[Path], label_files: list[Path]) -> dict:
    if len(reports) < 2:
        raise ValueError("At least two configurations are required")
    labels = {}
    for path in label_files:
        data = json.loads(path.read_bytes())
        labels.setdefault(data["run_sha256"], []).append(data)

    baseline = None
    fingerprints = set()
    configurations = []
    for path in reports:
        run, report_hash = load_run(path)
        rows = run["per_question"]
        ids = {row["id"] for row in rows}
        current = (
            run["dataset"]["sha256"],
            run["dataset"]["corpus_version"],
            run["mode"],
            frozenset(ids),
        )
        if (
            not rows
            or len(rows) != len(ids)
            or any(row["split"] != "dev" for row in rows)
        ):
            raise ValueError("Comparison requires distinct development questions")
        if baseline is not None and current != baseline:
            raise ValueError(
                "Comparison inputs differ in dataset, corpus, mode or question IDs"
            )
        baseline = current
        fingerprint = run["config_fingerprint"]
        if fingerprint in fingerprints:
            raise ValueError("Configurations must differ")
        fingerprints.add(fingerprint)

        summary = {}
        for tagged in labels.pop(report_hash, []):
            source = tagged["source"]
            if source not in ("human", "llm"):
                raise ValueError("Unknown label source")
            reviewed = [ReviewLabel.model_validate(label) for label in tagged["labels"]]
            if len(reviewed) != len({label.id for label in reviewed}) or any(
                label.id not in ids for label in reviewed
            ):
                raise ValueError("Invalid labels for comparison")
            if source in summary:
                raise ValueError("Use one label file per source per report")
            summary[source] = {
                "correctness": dict(
                    Counter(label.correctness or "unlabelled" for label in reviewed)
                ),
                "citation_support": dict(
                    Counter(
                        label.citation_support or "unlabelled" for label in reviewed
                    )
                ),
            }
        latency = [
            row["latency_ms"] for row in rows if row.get("latency_ms") is not None
        ]
        costs = [
            Decimal(row["total_cost"])
            for row in rows
            if row.get("total_cost") is not None
        ]
        configurations.append(
            {
                "report": str(path),
                "configuration": run["configuration"],
                "question_count": len(rows),
                "failure_count": sum(bool(row["failed"]) for row in rows),
                "dev_metrics": run["splits"]["dev"],
                "median_latency_ms": statistics.median(latency) if latency else None,
                "observed_total_cost": str(sum(costs, Decimal(0))) if costs else None,
                "rows_with_reported_cost": len(costs),
                "review": summary,
            }
        )
    if labels:
        raise ValueError("At least one label file does not match any report")
    assert baseline is not None
    return {
        "dataset_sha256": baseline[0],
        "mode": baseline[2],
        "configurations": configurations,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reports", nargs="+", type=Path)
    cli.add_argument("--top-k", nargs="+", type=int)
    cli.add_argument("--labels", nargs="*", type=Path, default=[])
    cli.add_argument(
        "--mode", choices=("deterministic", "live"), default="deterministic"
    )
    cli.add_argument(
        "--dataset", type=Path, default=Path("evals/datasets/rag_golden.jsonl")
    )
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if bool(args.reports) == bool(args.top_k):
        cli.error("Specify existing --reports or choose multiple --top-k values")
    reports = args.reports or []
    if not reports:
        if len(set(args.top_k)) < 2 or any(not 1 <= k <= 20 for k in args.top_k):
            cli.error("Select at least two distinct top-k values between 1 and 20")
        for k in sorted(set(args.top_k)):
            run = args.output.with_name(f"{args.output.stem}-k{k}.json")
            if run.exists():
                cli.error("Comparison would overwrite an existing report")
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.evaluate_rag",
                    "--mode",
                    args.mode,
                    "--split",
                    "dev",
                    "--output",
                    str(run),
                    "--dataset",
                    str(args.dataset),
                    "--top-k",
                    str(k),
                ],
                check=True,
            )
            reports.append(run)
    try:
        write_json(args.output, compare(reports, args.labels))
    except (OSError, ValueError, KeyError) as exc:
        cli.exit(
            1, f"Comparison failed ({type(exc).__name__}). Check the input reports.\n"
        )


if __name__ == "__main__":
    main()
