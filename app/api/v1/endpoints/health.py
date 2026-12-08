"""Liveness and database connectivity."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.core.config import Settings
from app.core.constants import APP_VERSION
from app.schemas.common import HealthResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health", response_model=HealthResponse)
def health(
    response: Response,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    database = "ok"
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("health check failed: %s", type(exc).__name__)
        database = "unavailable"
        response.status_code = 503
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        version=APP_VERSION,
        environment=settings.environment,
        database=database,
    )
