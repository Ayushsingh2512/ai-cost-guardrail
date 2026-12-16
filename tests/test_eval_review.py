import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from evals.benchmark_vectors import percentile
from evals.compare import compare
from evals.judge import JUDGE_PROMPT, score
from evals.review import export_sheet, import_sheet
from evals.schema import load_and_validate

DATASET = Path("evals/datasets/rag_golden.jsonl")


@pytest.fixture
def reports(tmp_path):
    question = next(row for row in load_and_validate(DATASET) if row["split"] == "dev")
    rows = [
        {
            "id": question["id"],
            "split": "dev",
            "answer": "fixture",
            "latency_ms": 11,
            "failed": False,
            "total_cost": "0.000123",
            "citation_validity": {"valid": 1},
            "citations": question["expected_evidence"],
        }
    ]
    reports = []
    for top_k in (3, 5):
        path = tmp_path / f"k{top_k}.json"
        data = {
            "mode": "deterministic",
            "dataset": {
                "sha256": hashlib.sha256(DATASET.read_bytes()).hexdigest(),
                "corpus_version": "fixture",
            },
            "config_fingerprint": f"config-{top_k}",
            "configuration": {"top_k": top_k},
            "splits": {"dev": {"recall_at_3": 0.5}},
            "per_question": rows,
        }
        path.write_text(json.dumps(data), encoding="utf-8")
        reports.append(path)
    return reports


def test_human_review_preserves_distinct_labels_and_decimal_comparison(
    reports, tmp_path
):
    first, second = reports
    sheet = export_sheet(first, DATASET)
    assert sheet["context"][sheet["labels"][0]["id"]][
        "structural_citation_validity"
    ] == {"valid": 1}
    sheet.update(reviewer="Reviewer", reviewed_on="2026-01-25")
    sheet["labels"][0].update(correctness="correct", citation_support="unsupported")
    file = tmp_path / "sheet.json"
    file.write_text(json.dumps(sheet), encoding="utf-8")
    imported = import_sheet(first, file)
    assert imported["reviewer"] == "Reviewer"
    assert imported["reviewed_on"] == "2026-01-25"
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(imported), encoding="utf-8")
    comparison = compare([first, second], [labels])
    result = comparison["configurations"][0]
    assert result["observed_total_cost"] == "0.000123"
    assert result["review"]["human"] == {
        "correctness": {"correct": 1},
        "citation_support": {"unsupported": 1},
    }
    with pytest.raises(ValueError, match="different report"):
        import_sheet(second, file)
    sheet["labels"].append(sheet["labels"][0])
    file.write_text(json.dumps(sheet), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        import_sheet(first, file)


def test_compare_rejects_test_split(reports):
    report = reports[1]
    data = json.loads(report.read_bytes())
    data["per_question"][0]["split"] = "test"
    report.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="development"):
        compare(reports, [])


def test_judge_records_prompt_and_validates_output(reports):
    sheet = export_sheet(reports[0], DATASET)
    raw = '{"correctness":"partial","citation_support":"unsupported"}'
    client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **_: SimpleNamespace(text=raw))
    )
    result = score(client, "fixture-judge", sheet)
    assert result["source"] == "llm"
    assert result["prompt"] == JUDGE_PROMPT
    assert result["model"] == "fixture-judge"
    assert result["labels"][0]["citation_support"] == "unsupported"
    raw = '{"correctness":"unknown","citation_support":"unsupported"}'
    with pytest.raises(ValidationError):
        score(client, "fixture-judge", sheet)


def test_vector_benchmark_percentiles_use_upper_rank():
    assert percentile([1, 2, 3, 5, 8], 0.95) == 8
