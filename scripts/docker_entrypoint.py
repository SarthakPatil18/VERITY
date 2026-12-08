"""Apply migrations, then replace this process with the API server.

The image does not contain a database password or an API key. Those come from
the environment at runtime. A failed migration prints a redacted message and
does not include a traceback.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from alembic.config import Config

from alembic import command
from app.core.logging import redact_text

_STORAGE = {
    "VERITY_ARTIFACT_DIR": "/app/artifacts",
    "VERITY_DATA_DIR": "/app/data",
    "VERITY_LOG_DIR": "/app/logs",
}


def ensure_writable(path: Path) -> None:
    """Create a storage directory and confirm this user can write a file there."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".verity-write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        raise SystemExit(f"Directory is not writable: {path}") from None


def migration_failure_message(exc: BaseException) -> str:
    return redact_text(f"database migration failed: {type(exc).__name__}: {exc}")


def main() -> None:
    for name, default in _STORAGE.items():
        ensure_writable(Path(os.environ.get(name, default)))
    try:
        command.upgrade(Config("alembic.ini"), "head")
    except Exception as exc:
        print(migration_failure_message(exc), file=sys.stderr)
        raise SystemExit(1) from None
    host = os.environ.get("VERITY_HOST", "0.0.0.0")
    port = os.environ.get("VERITY_PORT", "8741")
    os.execvp(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:create_app",
            "--factory",
            "--host",
            host,
            "--port",
            port,
        ],
    )


if __name__ == "__main__":
    main()
