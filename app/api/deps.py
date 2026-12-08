"""Request-scoped services."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.agents.explanation.generator import ExplanationGenerator
from app.core.config import Settings
from app.services.alert_service import AlertService
from app.services.dataset_cache import DatasetCache
from app.services.dataset_service import DatasetService
from app.services.experiment_service import ExperimentService
from app.services.investigation_service import InvestigationService
from app.services.model_service import ModelService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_cache(request: Request) -> DatasetCache:
    return request.app.state.dataset_cache


def get_explainer(request: Request) -> ExplanationGenerator:
    return request.app.state.explanation_generator


def get_dataset_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetService:
    return DatasetService(session, settings)


def get_model_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    cache: DatasetCache = Depends(get_cache),
) -> ModelService:
    return ModelService(session, settings, cache)


def get_alert_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    cache: DatasetCache = Depends(get_cache),
) -> AlertService:
    return AlertService(session, settings, cache)


def get_investigation_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    cache: DatasetCache = Depends(get_cache),
    explainer: ExplanationGenerator = Depends(get_explainer),
) -> InvestigationService:
    return InvestigationService(session, settings, cache, explainer)


def get_experiment_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    cache: DatasetCache = Depends(get_cache),
    investigations: InvestigationService = Depends(get_investigation_service),
) -> ExperimentService:
    return ExperimentService(session, settings, cache, investigations)
