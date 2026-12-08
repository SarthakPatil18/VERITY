"""Shared fixtures. Tests do not need CICIDS2017 or a language-model key."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.fixtures.synthetic import write_synthetic_cicids


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    artifacts = tmp_path / "artifacts"
    logs = tmp_path / "logs"
    data.mkdir()
    artifacts.mkdir()
    logs.mkdir()
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'verity.db'}",
        artifact_dir=artifacts,
        data_dir=data,
        log_dir=logs,
        auto_create_tables=True,
        llm_provider="template",
        log_level="WARNING",
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def synthetic_csv(settings: Settings) -> Path:
    return write_synthetic_cicids(settings.data_dir / "cicids" / "sample.csv")
