"""Metric definitions and the latest stored experiment result."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_experiment_service
from app.core.constants import METRIC_DEFINITIONS
from app.schemas.experiment import MetricsResponse
from app.services.experiment_service import ExperimentService

router = APIRouter()


@router.get("/metrics", response_model=MetricsResponse)
def metrics(
    experiment_id: str | None = Query(default=None),
    service: ExperimentService = Depends(get_experiment_service),
) -> MetricsResponse:
    experiment = service.get(experiment_id) if experiment_id else service.latest()
    if experiment is None:
        return MetricsResponse(definitions=METRIC_DEFINITIONS)
    return MetricsResponse(
        definitions=METRIC_DEFINITIONS,
        experiment_id=experiment.experiment_id,
        metrics=experiment.metrics,
        limitations=experiment.limitations,
    )
