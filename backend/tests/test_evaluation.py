from pathlib import Path

import pytest

from evaluate_rag import load_cases
from app.services.evaluation import average, citation_metrics, document_metrics


def test_document_metrics_use_document_level_denominators():
    metrics = document_metrics(["unrelated.md", "one.md", "one.md", "two.md"], ["one.md", "two.md"], top_k=3)
    assert metrics == {"recall_at_1": 0.0, "recall_at_k": 1.0, "mrr": 0.5}
    assert document_metrics([], ["one.md"])["recall_at_k"] == 0
    assert document_metrics(["one.md"], ["one.md", "two.md"])["recall_at_1"] == 0.5
    assert document_metrics(["one.md"], [])["mrr"] is None


def test_missing_citations_do_not_turn_into_perfect_quality_scores():
    sources = [{"citation_id": 1}]
    assert citation_metrics("内容[1][99]", sources)["citation_id_validity"] == 0.5
    assert citation_metrics("没有引用", sources)["citation_id_validity"] is None
    assert average([None, 0, 1]) == 0.5
    assert average([None]) is None


def test_fixed_dataset_is_complete_and_splits_are_disjoint():
    path = Path(__file__).resolve().parents[1] / "evaluation/atlas_cases.jsonl"
    all_cases = load_cases(path)
    dev, holdout = load_cases(path, "dev"), load_cases(path, "holdout")
    assert len(all_cases) == 50
    assert len(dev) == 40 and len(holdout) == 10
    assert not {case["id"] for case in dev} & {case["id"] for case in holdout}
    assert {case["category"] for case in all_cases} == {"single", "cross_document", "follow_up", "unanswerable"}
    assert all(case.get("retrieval_query") for case in all_cases if case["category"] == "follow_up")


def test_invalid_dataset_is_rejected_instead_of_silently_dropping_cases(tmp_path):
    path = tmp_path / "invalid.jsonl"
    path.write_text('{"id":"duplicate","question":"问题","expected_sources":[],"split":"dev"}\n' * 2)
    with pytest.raises(ValueError, match="唯一"):
        load_cases(path)
