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
        405: {
            "model": ErrorResponse,
            "description": "This method is not implemented for the path. The body code is method_not_allowed.",
        },
        409: {
            "model": ErrorResponse,
            "description": "Conflict, or evaluate, investigation, or experiment cannot load the model artifact.",
        },
        413: {"model": ErrorResponse, "description": "Request body exceeds the configured limit."},
        422: {"model": ErrorResponse, "description": "Request validation failed."},
        500: {
            "model": ErrorResponse,
            "description": (
                "internal_error for an unexpected failure, invalid_investigation_state "
                "for an illegal transition, or experiment_failed when an experiment stops. "
                "The unexpected-error message is generic."
            ),
        },
        502: {
            "model": ErrorResponse,
            "description": (
                "retrieval_failed or explanation_failed only when that exception reaches "
                "this handler. Investigation and experiment execution catch both and return "
                "the stored record: a retrieval failure is NEEDS_REVIEW, and an explanation "
                "failure sets explanation_error."
            ),
        },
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
