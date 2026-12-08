"""Train and evaluate the stored baseline."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_model_service
from app.schemas.prediction import (
    EvaluationReport,
    ModelEvaluateRequest,
    ModelListResponse,
    ModelResponse,
    ModelTrainRequest,
)
from app.services.model_service import ModelService

router = APIRouter(prefix="/models")


@router.get("", response_model=ModelListResponse)
def list_models(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
    service: ModelService = Depends(get_model_service),
) -> ModelListResponse:
    items, total = service.list(limit, offset)
    return ModelListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("/train", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
def train_model(
    body: ModelTrainRequest,
    service: ModelService = Depends(get_model_service),
) -> ModelResponse:
    return service.train(
        dataset_id=body.dataset_id,
        name=body.name,
        seed=body.seed,
        calibration=body.calibration,
    )


@router.post("/evaluate", response_model=EvaluationReport)
def evaluate_model(
    body: ModelEvaluateRequest,
    service: ModelService = Depends(get_model_service),
) -> EvaluationReport:
    return service.evaluate(body.model_id, body.split)
