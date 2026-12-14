from __future__ import annotations

import pytest

from app.evaluation.comparison import compare_experiments


def _make_export(condition: str, cases: list[dict], *, cohort_sha256: str = "abc123") -> dict:
    return {
        "condition": condition,
        "config": {
            "cohort_sha256": cohort_sha256,
            "dataset_version": "v1",
            "model_version": "m1",
            "artifact_sha256": "hash1",
            "calibration_method": "sigmoid",
        },
        "metrics": {"cases": cases},
    }


def test_compare_experiments_computes_mcnemar_and_bootstrap() -> None:
    cases_a = [
        {
            "evidence_id": "e1",
            "verdict": "BENIGN",
            "ground_truth_label": "BENIGN",
            "duration_ms": 10.0,
        },
        {
            "evidence_id": "e2",
            "verdict": "BENIGN",
            "ground_truth_label": "MALICIOUS",
            "duration_ms": 12.0,
        },
        {
            "evidence_id": "e3",
            "verdict": "NEEDS_REVIEW",
            "ground_truth_label": "MALICIOUS",
            "duration_ms": 14.0,
        },
        {
            "evidence_id": "e4",
            "verdict": "MALICIOUS",
            "ground_truth_label": "MALICIOUS",
            "duration_ms": 11.0,
        },
    ]
    cases_b = [
        {
            "evidence_id": "e1",
            "verdict": "BENIGN",
            "ground_truth_label": "BENIGN",
            "duration_ms": 20.0,
        },
        {
            "evidence_id": "e2",
            "verdict": "MALICIOUS",
            "ground_truth_label": "MALICIOUS",
            "duration_ms": 22.0,
        },
        {
            "evidence_id": "e3",
            "verdict": "MALICIOUS",
            "ground_truth_label": "MALICIOUS",
            "duration_ms": 24.0,
        },
        {
            "evidence_id": "e4",
            "verdict": "MALICIOUS",
            "ground_truth_label": "MALICIOUS",
            "duration_ms": 21.0,
        },
    ]
    exp_a = _make_export("ml_baseline", cases_a)
    exp_b = _make_export("investigation_bounded_requery", cases_b)

    result = compare_experiments(exp_a, exp_b, n_bootstrap=200, seed=42)
    assert result["n_paired"] == 4
    strict = result["mcnemar_strict_accuracy"]
    assert strict["n_a_only"] == 0
    assert strict["n_b_only"] == 2
    assert strict["accuracy_diff"] == pytest.approx(0.5)
    assert strict["p_value"] == pytest.approx(0.5)

    fin = result["mcnemar_both_finalized_accuracy"]
    assert fin["n_pairs"] == 3
    assert fin["n_b_only"] == 1

    boot = result["paired_bootstrap"]
    assert boot["mean_latency_ms_diff"]["mean_diff"] == pytest.approx(10.0)
    assert boot["needs_review_rate_diff"]["mean_diff"] == pytest.approx(-0.25)
    assert any("source_ip" in item for item in result["limitations"])


def test_compare_experiments_rejects_mismatched_cohort() -> None:
    cases = [{"evidence_id": "e1", "verdict": "BENIGN", "ground_truth_label": "BENIGN"}]
    exp_a = _make_export("ml_baseline", cases, cohort_sha256="c1")
    exp_b = _make_export("oracle_retrieval", cases, cohort_sha256="c2")
    with pytest.raises(ValueError, match="cohort_sha256"):
        compare_experiments(exp_a, exp_b)
