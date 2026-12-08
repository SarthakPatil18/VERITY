"""Liveness and database connectivity."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.core.config import Settings
from app.core.constants import APP_VERSION
from app.core.logging import log_event
from app.schemas.common import HealthResponse, LivenessResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health/live", response_model=LivenessResponse)
def liveness() -> LivenessResponse:
    """Process is running. This check does not touch the database."""
    return LivenessResponse(status="ok", version=APP_VERSION)


@router.get("/health/ready", response_model=HealthResponse)
def readiness(
    response: Response,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Database accepts a query. HTTP 503 when it does not."""
    return _database_health(response, session, settings)


@router.get("/health", response_model=HealthResponse)
def health(
    response: Response,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    return _database_health(response, session, settings)


def _database_health(response: Response, session: Session, settings: Settings) -> HealthResponse:
    database = "ok"
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:
        log_event(
            logger,
            "database_error",
            level=logging.ERROR,
            category="application_error",
            outcome="health_check",
            exception_type=type(exc).__name__,
        )
        database = "unavailable"
        response.status_code = 503
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        version=APP_VERSION,
        environment=settings.environment,
        database=database,
    )
