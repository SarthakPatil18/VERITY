"""Image and Compose layout. These tests do not build a container."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _entrypoint():
    path = ROOT / "scripts" / "docker_entrypoint.py"
    spec = importlib.util.spec_from_file_location("docker_entrypoint", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_image_installs_hashed_dependencies_as_a_non_root_user() -> None:
    dockerfile = _text("Dockerfile")
    assert "USER verity" in dockerfile
    assert "--require-hashes" in dockerfile
    assert "requirements/runtime.txt" in dockerfile
    assert "requirements/build.txt" in dockerfile
    assert "--no-deps" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "/api/v1/health/ready" in dockerfile
    assert "VERITY_LLM_API_KEY" not in dockerfile
    assert "VERITY_DATABASE_URL" not in dockerfile
    assert "PASSWORD" not in dockerfile
    runtime = _text("requirements/runtime.txt")
    assert "fastapi==0.165.2" in runtime
    assert "httpx==0.29.0" in runtime
    assert "psycopg-binary==3.3.10" in runtime
    assert "--hash=sha256:" in runtime
    assert "httpx2==" not in runtime


def test_compose_persists_data_and_does_not_embed_a_password() -> None:
    compose = _text("docker-compose.yml")
    assert "verity_pg:/var/lib/postgresql/data" in compose
    assert "./artifacts:/app/artifacts" in compose
    assert "./data:/app/data" in compose
    assert "./logs:/app/logs" in compose
    assert "VERITY_DATABASE_URL" in compose
    assert "VERITY_POSTGRES_PASSWORD" in compose
    assert "verity:verity" not in compose
    assert "/api/v1/health/ready" in compose
    assert "127.0.0.1:8741:8741" in compose


def test_storage_directories_must_be_writable(tmp_path: Path) -> None:
    ensure_writable = _entrypoint().ensure_writable
    target = tmp_path / "artifacts"
    ensure_writable(target)
    assert target.is_dir()
    assert not (target / ".verity-write-probe").exists()
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0o500)
    with pytest.raises(SystemExit, match="not writable"):
        ensure_writable(blocked)
    blocked.chmod(0o700)


def test_migration_failure_redacts_a_database_password() -> None:
    message = _entrypoint().migration_failure_message(
        RuntimeError("could not connect to postgresql://verity:s3cret@db:5432/verity")
    )
    assert message.startswith("database migration failed: RuntimeError:")
    assert "s3cret" not in message
    assert "[REDACTED]" in message
