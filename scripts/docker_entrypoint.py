"""Apply migrations, then replace this process with the API server.

The image does not contain a database password or an API key. Those come from
the environment at runtime.
"""

from __future__ import annotations

import os
import sys

from alembic.config import Config

from alembic import command


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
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
