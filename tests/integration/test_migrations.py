"""Alembic upgrade creates the same tables as the SQLAlchemy metadata."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import get_settings
from app.storage.tables import Base


def test_alembic_upgrade_matches_metadata(tmp_path: Path, monkeypatch) -> None:
    database = tmp_path / "migrated.db"
    monkeypatch.setenv("VERITY_DATABASE_URL", f"sqlite:///{database}")
    get_settings.cache_clear()
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    names = set(inspect(engine).get_table_names())
    expected = set(Base.metadata.tables) | {"alembic_version"}
    assert expected <= names
    get_settings.cache_clear()
