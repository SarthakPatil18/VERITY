"""The export is the stored row. It does not add a research result."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from app.evaluation.export import EXPORT_NOTE, export_document
from app.schemas.experiment import ExperimentResponse


def test_export_document_round_trips_without_adding_a_metric() -> None:
    experiment = ExperimentResponse(
        experiment_id="e1",
        name="synthetic-check",
        status="COMPLETED",
        condition="investigation_bounded_requery",
        dataset_id="synthetic",
        dataset_version="v",
        model_id="m",
        model_version="1.abc",
        seed=7,
        config={
            "cohort_sha256": "abc",
            "split_details": {"name": "test", "seed": 42},
            "seeds": {"experiment": 7, "split": 42, "model": 42},
            "retrieval": {"temporal_window_seconds": 300},
            "calibration_method": "sigmoid",
        },
        metrics={"n_cohort": 0, "cases": [], "faithfulness": {"sample_evidence_ids": []}},
        limitations=["The four conditions share a cohort."],
        investigation_ids=[],
        error=None,
        started_at=datetime(2026, 12, 8, tzinfo=UTC),
        ended_at=None,
    )
    document = export_document(experiment)
    assert document["note"] == EXPORT_NOTE
    assert "not a CICIDS2017 result" in document["note"]
    restored = json.loads(json.dumps(document))
    assert restored["format_version"] == 1
    assert restored["condition"] == "investigation_bounded_requery"
    assert restored["seed"] == 7
    assert restored["config"]["seeds"]["model"] == 42
    assert restored["metrics"] == experiment.metrics
    assert "accuracy" not in restored["metrics"]
