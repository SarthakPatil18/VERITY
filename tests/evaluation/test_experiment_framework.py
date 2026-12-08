"""Cohort, stored configuration, and repeat protection.

The frame is synthetic. Metrics in this file are pipeline checks, not CICIDS2017 results.
"""

from __future__ import annotations

import pytest

from app.agents.explanation.generator import ExplanationGenerator
from app.core.exceptions import ConflictError
from app.evaluation.cohort import cohort_digest, select_cohort
from app.evaluation.metrics import experiment_metrics
from app.integrations.llm.template import TemplateExplanationProvider
from app.schemas.experiment import ExperimentCreateRequest
from app.services.dataset_cache import DatasetCache
from app.services.dataset_service import DatasetService
from app.services.experiment_service import ExperimentService
from app.services.investigation_service import InvestigationService
from app.services.model_service import ModelService
from app.storage.database import session_scope
from tests.fixtures.synthetic import write_synthetic_cicids


def test_cohort_is_stable_and_does_not_depend_on_row_order() -> None:
    first = select_cohort(["b", "a", "c", "a"], seed=42, limit=None)
    second = select_cohort(["c", "b", "a"], seed=42, limit=None)
    assert first == second
    assert cohort_digest(first) == cohort_digest(second)
    assert select_cohort(["a", "b", "c", "d"], seed=42, limit=2) == select_cohort(
        ["d", "c", "b", "a"], seed=42, limit=2
    )
    assert select_cohort(["a", "b", "c", "d"], seed=1, limit=None) != select_cohort(
        ["a", "b", "c", "d"], seed=2, limit=None
    )


def test_metrics_keep_raw_and_calibrated_scores_apart() -> None:
    report = experiment_metrics(
        [
            {
                "verdict": "MALICIOUS",
                "truth": "MALICIOUS",
                "probability_malicious": 0.8,
                "raw_probability_malicious": 0.6,
                "duration_ms": 10.0,
                "requery_rounds": 1,
                "evidence_count": 2,
                "retrieval_operations": 2,
                "retrieval_failures": 0,
                "explanation_error": None,
                "fidelity": {
                    "fidelity_gap": -0.1,
                    "influential_feature_impact": 0.4,
                    "control_feature_impact": 0.3,
                },
            },
            {
                "verdict": "BENIGN",
                "truth": "BENIGN",
                "probability_malicious": 0.2,
                "raw_probability_malicious": 0.3,
                "duration_ms": 8.0,
                "requery_rounds": 0,
                "evidence_count": 1,
                "retrieval_operations": 1,
                "retrieval_failures": 0,
                "explanation_error": None,
                "fidelity": None,
            },
            {
                "verdict": "NEEDS_REVIEW",
                "truth": "BENIGN",
                "probability_malicious": 0.4,
                "raw_probability_malicious": 0.5,
                "duration_ms": 12.0,
                "requery_rounds": 0,
                "evidence_count": 1,
                "retrieval_operations": 1,
                "retrieval_failures": 0,
                "explanation_error": "provider down",
                "fidelity": None,
            },
        ],
        calibration_method="sigmoid",
        n_cohort=4,
        n_excluded=1,
    )
    assert report["n_cohort"] == 4
    assert report["n_excluded"] == 1
    assert report["n_finalized"] == 2
    assert report["needs_review_rate"] == pytest.approx(1 / 3)
    assert report["finalization_rate"] == pytest.approx(2 / 3)
    assert report["classification_finalized"]["per_class_recall"]["MALICIOUS"] == pytest.approx(1.0)
    assert report["classification_finalized"]["false_positive_rate"] == pytest.approx(0.0)
    assert report["classification_finalized"]["confusion_matrix_labels"] == ["BENIGN", "MALICIOUS"]
    assert (
        report["calibration"]["brier_score_calibrated"]
        != report["calibration"]["brier_score_uncalibrated"]
    )
    assert report["calibration"]["reliability_bins"]
    assert report["investigation"]["evidence_volume"] == 4
    assert report["investigation"]["retrieval_operations"] == 4
    assert report["investigation"]["mean_requery_rounds"] == pytest.approx(1 / 3)
    assert report["faithfulness"]["mean_fidelity_gap"] == pytest.approx(-0.1)
    assert report["faithfulness"]["mean_influential_feature_impact"] == pytest.approx(0.4)
    assert report["faithfulness"]["mean_control_feature_impact"] == pytest.approx(0.3)
    assert report["faithfulness"]["explanation_failures"] == 1


def test_four_conditions_share_a_cohort_and_a_repeat_does_not_overwrite(settings, tmp_path) -> None:
    csv_path = write_synthetic_cicids(tmp_path / "sample.csv")
    from app.data.pipeline import prepare_cicids2017

    prepared = prepare_cicids2017(
        csv_path,
        seed=42,
        train_fraction=settings.train_fraction,
        validation_fraction=settings.validation_fraction,
        max_bytes=settings.max_dataset_bytes,
    )
    with session_scope(settings) as session:
        dataset = DatasetService(session, settings).register_prepared(
            prepared, name="CICIDS2017", source="synthetic", version="test"
        )
        model = ModelService(session, settings, DatasetCache()).train(
            dataset_id=dataset.dataset_id, name="logistic_baseline", seed=42, calibration="sigmoid"
        )
        service = _service(session, settings)
        baseline = service.run(
            _request("baseline", dataset.dataset_id, model.model_id, "ml_baseline")
        )
        oracle = service.run(
            _request("oracle", dataset.dataset_id, model.model_id, "oracle_retrieval")
        )
        no_requery = service.run(
            _request("none", dataset.dataset_id, model.model_id, "investigation_no_requery")
        )
        bounded = service.run(
            _request("bounded", dataset.dataset_id, model.model_id, "investigation_bounded_requery")
        )
        with pytest.raises(ConflictError, match="left unchanged"):
            service.run(_request("baseline", dataset.dataset_id, model.model_id, "ml_baseline"))
        repeated = service.run(
            _request(
                "baseline-again",
                dataset.dataset_id,
                model.model_id,
                "ml_baseline",
                allow_repeat=True,
            )
        )
        stored = service.get(baseline.experiment_id)
    runs = [baseline, oracle, no_requery, bounded]
    digests = {item.config["cohort_sha256"] for item in runs}
    assert len(digests) == 1
    assert baseline.config["cohort_evidence_ids"] == oracle.config["cohort_evidence_ids"]
    assert "Not an accuracy upper bound" in oracle.config["condition_claim"]
    assert "not an accuracy upper bound" in " ".join(oracle.limitations).lower()
    for item in runs:
        assert item.config["dataset_id"] == dataset.dataset_id
        assert item.config["dataset_version"] == dataset.version
        assert item.config["model_version"] == model.version
        assert item.config["seeds"]["experiment"] == 7
        assert item.config["seeds"]["model"] == 42
        assert item.config["split_details"]["name"] == "test"
        assert item.config["split_details"]["strategy"]
        assert item.metrics["n_cohort"] == 4
        case = item.metrics["cases"][0]
        assert case["included"] is True
        assert case["predicted_label"] in {"BENIGN", "MALICIOUS"}
        assert case["ground_truth_joined_after_investigation"] is True
        assert "label_original" not in case
        assert "evidence_ids" in case
        assert "decision_reason" in case
        assert "requery_rounds" in case
    assert oracle.metrics["investigation"]["mean_requery_rounds"] == pytest.approx(0.0)
    assert stored.metrics["n_alerts"] == baseline.metrics["n_alerts"]
    assert stored.experiment_id != repeated.experiment_id
    assert repeated.metrics["n_cohort"] == baseline.metrics["n_cohort"]


def _service(session, settings) -> ExperimentService:
    cache = DatasetCache()
    investigations = InvestigationService(
        session, settings, cache, ExplanationGenerator(TemplateExplanationProvider())
    )
    return ExperimentService(session, settings, cache, investigations)


def _request(
    name: str,
    dataset_id: str,
    model_id: str,
    condition: str,
    *,
    allow_repeat: bool = False,
) -> ExperimentCreateRequest:
    return ExperimentCreateRequest(
        name=name,
        dataset_id=dataset_id,
        model_id=model_id,
        condition=condition,  # type: ignore[arg-type]
        seed=7,
        split="test",
        limit=4,
        faithfulness_sample_size=2,
        allow_repeat=allow_repeat,
    )
