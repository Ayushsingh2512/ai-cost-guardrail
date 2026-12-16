"""Export, validate and import human RAG review labels."""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.content_secrets import scrub
from evals.datasets.corpus import SYNTHETIC_CORPUS
from evals.schema import load_and_validate

Correctness = Literal["correct", "partial", "incorrect", "not_applicable"]
CitationSupport = Literal["supported", "mixed", "unsupported", "not_applicable"]


class ReviewLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1)
    correctness: Correctness | None = None
    citation_support: CitationSupport | None = None
    note: str = Field(default="", max_length=4000)


class Sheet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    run_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    reviewer: str = Field(min_length=1, max_length=160, pattern=r"\S")
    reviewed_on: date
    labels: list[ReviewLabel]
    context: dict[str, dict] = Field(default_factory=dict)


def load_run(path: Path) -> tuple[dict, str]:
    payload = path.read_bytes()
    return json.loads(payload), hashlib.sha256(payload).hexdigest()


def collect_evidence(references: list[dict]) -> list[dict]:
    evidence = []
    for ref in references:
        document_id = ref["document_id"]
        index = ref["chunk_index"]
        chunks = SYNTHETIC_CORPUS.get(document_id, [])
        evidence.append(
            {
                "document_id": document_id,
                "chunk_index": index,
                "text": scrub(chunks[index]) if 0 <= index < len(chunks) else None,
            }
        )
    return evidence


def export_sheet(report: Path, dataset: Path) -> dict:
    run, fingerprint = load_run(report)
    if hashlib.sha256(dataset.read_bytes()).hexdigest() != run["dataset"]["sha256"]:
        raise ValueError("Dataset differs from the one recorded in the report")
    questions = {row["id"]: row for row in load_and_validate(dataset)}
    context = {}
    for row in run["per_question"]:
        key = row["id"]
        golden = questions[key]
        context[key] = {
            "query": scrub(golden["query"]),
            "reference_answer": scrub(golden["reference_answer"] or ""),
            "expected_evidence": golden["expected_evidence"],
            "response": scrub(row.get("answer") or ""),
            "citations": row.get("citations", []),
            "cited_evidence": collect_evidence(row.get("citations", [])),
            "structural_citation_validity": row.get("citation_validity"),
        }
    return {
        "version": 1,
        "run_sha256": fingerprint,
        "reviewer": "",
        "reviewed_on": "",
        "labels": [
            {"id": key, "correctness": None, "citation_support": None, "note": ""}
            for key in context
        ],
        "context": context,
    }


def import_sheet(report: Path, sheet_path: Path) -> dict:
    run, fingerprint = load_run(report)
    sheet = Sheet.model_validate_json(sheet_path.read_bytes())
    ids = [label.id for label in sheet.labels]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate question IDs")
    if set(ids) != {row["id"] for row in run["per_question"]}:
        raise ValueError("The review must contain exactly the report's question IDs")
    if sheet.run_sha256 != fingerprint:
        raise ValueError("The review belongs to a different report")
    return {
        "version": 1,
        "source": "human",
        "run_sha256": fingerprint,
        "reviewer": scrub(sheet.reviewer.strip()),
        "reviewed_on": sheet.reviewed_on.isoformat(),
        "labels": [
            {**label.model_dump(), "note": scrub(label.note)} for label in sheet.labels
        ],
    }


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2)
        output.write("\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("export", "import"))
    cli.add_argument("--report", type=Path, required=True)
    cli.add_argument(
        "--dataset", type=Path, default=Path("evals/datasets/rag_golden.jsonl")
    )
    cli.add_argument("--sheet", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    try:
        if args.action == "export":
            data = export_sheet(args.report, args.dataset)
        elif args.sheet:
            data = import_sheet(args.report, args.sheet)
        else:
            cli.error("Import requires --sheet")
        write_json(args.output, data)
    except (OSError, KeyError, ValueError) as exc:
        cli.exit(
            1, f"Review failed ({type(exc).__name__}). Check the schema and run hash.\n"
        )


if __name__ == "__main__":
    main()
