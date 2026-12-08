"""VERITY application factory.

Run with:
    uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.explanation.generator import ExplanationGenerator
from app.api.errors import register_exception_handlers
from app.api.middleware import (
    FetchSiteMiddleware,
    RequestSizeMiddleware,
    UnhandledErrorMiddleware,
)
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.constants import APP_VERSION
from app.core.files import restrict_directory, restrict_sqlite_files, use_private_umask
from app.core.logging import configure_logging
from app.integrations.llm.provider import build_explanation_provider
from app.services.dataset_cache import DatasetCache
from app.storage.database import create_session_factory
from app.storage.tables import Base

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    use_private_umask()
    restrict_directory(settings.artifact_dir)
    restrict_directory(settings.data_dir)
    restrict_directory(settings.log_dir)
    configure_logging(settings)
    engine, session_factory = create_session_factory(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("VERITY starting %s", app.state.settings.public_dict())
        if app.state.settings.auto_create_tables:
            Base.metadata.create_all(bind=app.state.engine)
        restrict_sqlite_files(app.state.settings.database_url)
        yield
        logger.info("VERITY disposing the database engine")
        app.state.engine.dispose()

    app = FastAPI(
        title="VERITY",
        version=APP_VERSION,
        summary="Evidence-based investigation triage for security alerts.",
        description=(
            "Research backend for comparing a conventional classifier with a bounded "
            "evidence-retrieval investigation. Explanations are read-only. "
            "This deployment does not authenticate callers and is for local research use."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.dataset_cache = DatasetCache()
    app.state.explanation_generator = ExplanationGenerator(build_explanation_provider(settings))
    app.add_middleware(FetchSiteMiddleware)
    app.add_middleware(RequestSizeMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(UnhandledErrorMiddleware)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["*"],
        )
    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"name": "VERITY", "docs": "/docs", "health": "/api/v1/health"}

    return app


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
    )
