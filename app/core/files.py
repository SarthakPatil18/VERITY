"""Owner-only permissions for files this process creates."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy.engine.url import make_url


def use_private_umask() -> None:
    """New files are owner-readable even if a library does not chmod them."""
    os.umask(0o077)


def restrict_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)


def restrict_file(path: Path) -> None:
    if path.is_file():
        path.chmod(0o600)


def sqlite_database_file(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite"):
        return None
    database = make_url(database_url).database
    if not database or database == ":memory:":
        return None
    return Path(database)


def restrict_sqlite_files(database_url: str) -> None:
    path = sqlite_database_file(database_url)
    if path is None:
        return
    restrict_file(path)
    for suffix in ("-wal", "-shm"):
        restrict_file(Path(f"{path}{suffix}"))
