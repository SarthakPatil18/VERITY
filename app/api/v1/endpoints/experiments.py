"""Reproducible experimental conditions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_experiment_service
from app.schemas.experiment import (
    ExperimentCreateRequest,
    ExperimentListResponse,
    ExperimentResponse,
)
from app.services.experiment_service import ExperimentService

router = APIRouter(prefix="/experiments")


@router.get("", response_model=ExperimentListResponse)
def list_experiments(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
    service: ExperimentService = Depends(get_experiment_service),
) -> ExperimentListResponse:
    items, total = service.list(limit, offset)
    return ExperimentListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=ExperimentResponse, status_code=status.HTTP_201_CREATED)
def create_experiment(
    body: ExperimentCreateRequest,
    service: ExperimentService = Depends(get_experiment_service),
) -> ExperimentResponse:
    return service.run(body)


@router.get("/{experiment_id}", response_model=ExperimentResponse)
def get_experiment(
    experiment_id: str,
    service: ExperimentService = Depends(get_experiment_service),
) -> ExperimentResponse:
    return service.get(experiment_id)
