"""Version 1 router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    alerts,
    datasets,
    experiments,
    health,
    investigations,
    metrics,
    models,
)
from app.schemas.common import ErrorResponse

api_router = APIRouter(
    responses={
        400: {"model": ErrorResponse, "description": "The dataset or request was rejected."},
        403: {"model": ErrorResponse, "description": "Cross-site state-changing request."},
        404: {"model": ErrorResponse, "description": "Unknown id or route."},
        409: {
            "model": ErrorResponse,
            "description": "Conflict, or the model artifact is not ready.",
        },
        413: {"model": ErrorResponse, "description": "Request body exceeds the configured limit."},
        422: {"model": ErrorResponse, "description": "Request validation failed."},
        500: {"model": ErrorResponse, "description": "Unexpected error. The message is generic."},
        502: {"model": ErrorResponse, "description": "Retrieval failed."},
        503: {
            "model": ErrorResponse,
            "description": "The database could not complete the request.",
        },
    }
)
api_router.include_router(health.router, tags=["health"])
api_router.include_router(datasets.router, tags=["datasets"])
api_router.include_router(models.router, tags=["models"])
api_router.include_router(alerts.router, tags=["alerts"])
api_router.include_router(investigations.router, tags=["investigations"])
api_router.include_router(experiments.router, tags=["experiments"])
api_router.include_router(metrics.router, tags=["metrics"])
