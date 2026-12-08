"""JSON export of one stored experiment. This is not a new tracking system."""

from __future__ import annotations

from app.schemas.experiment import ExperimentResponse

EXPORT_FORMAT = "verity.experiment"
EXPORT_VERSION = 1
EXPORT_NOTE = (
    "This file is the stored row for one run. Numbers in it were computed for that run. "
    "A synthetic fixture is not a CICIDS2017 result."
)


def export_document(experiment: ExperimentResponse) -> dict:
    """Copy the stored experiment into a stable JSON object.

    The case log stays inside ``metrics``. List responses omit it; this
    export is one experiment and keeps it.
    """
    payload = experiment.model_dump(mode="json")
    return {
        "format": EXPORT_FORMAT,
        "format_version": EXPORT_VERSION,
        "note": EXPORT_NOTE,
        "experiment_id": payload["experiment_id"],
        "name": payload["name"],
        "status": payload["status"],
        "condition": payload["condition"],
        "dataset_id": payload["dataset_id"],
        "dataset_version": payload["dataset_version"],
        "model_id": payload["model_id"],
        "model_version": payload["model_version"],
        "seed": payload["seed"],
        "config": payload["config"],
        "metrics": payload["metrics"],
        "limitations": payload["limitations"],
        "investigation_ids": payload["investigation_ids"],
        "error": payload["error"],
        "started_at": payload["started_at"],
        "ended_at": payload["ended_at"],
    }
