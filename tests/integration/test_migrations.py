"""Alembic upgrade and downgrade on a clean SQLite database."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import get_settings
from app.storage.tables import Base


def _names(engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def _columns(engine, table: str) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns(table)}


def _foreign_keys(engine, table: str) -> set[tuple[tuple[str, ...], str, tuple[str, ...]]]:
    found = set()
    for item in inspect(engine).get_foreign_keys(table):
        found.add(
            (
                tuple(item["constrained_columns"]),
                item["referred_table"],
                tuple(item["referred_columns"]),
            )
        )
    return found


def test_alembic_upgrade_downgrade_matches_metadata(tmp_path: Path, monkeypatch) -> None:
    database = tmp_path / "migrated.db"
    monkeypatch.setenv("VERITY_DATABASE_URL", f"sqlite:///{database}")
    get_settings.cache_clear()
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    expected_tables = set(Base.metadata.tables)
    assert expected_tables <= _names(engine)
    assert "alembic_version" in _names(engine)
    for name, table in Base.metadata.tables.items():
        assert _columns(engine, name) == set(table.columns.keys())
        expected_fks = set()
        for constraint in table.foreign_key_constraints:
            expected_fks.add(
                (
                    tuple(column.name for column in constraint.columns),
                    constraint.referred_table.name,
                    tuple(element.column.name for element in constraint.elements),
                )
            )
        assert _foreign_keys(engine, name) == expected_fks
    created = create_engine(f"sqlite:///{tmp_path / 'created.db'}")
    Base.metadata.create_all(created)
    for name in expected_tables:
        assert _columns(created, name) == _columns(engine, name)
        assert _foreign_keys(created, name) == _foreign_keys(engine, name)

    command.downgrade(config, "base")
    remaining = _names(engine)
    assert expected_tables.isdisjoint(remaining)
    assert "alembic_version" in remaining

    command.upgrade(config, "head")
    assert expected_tables <= _names(engine)
    get_settings.cache_clear()
    engine.dispose()
    created.dispose()
