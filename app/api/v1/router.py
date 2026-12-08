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

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(datasets.router, tags=["datasets"])
api_router.include_router(models.router, tags=["models"])
api_router.include_router(alerts.router, tags=["alerts"])
api_router.include_router(investigations.router, tags=["investigations"])
api_router.include_router(experiments.router, tags=["experiments"])
api_router.include_router(metrics.router, tags=["metrics"])
