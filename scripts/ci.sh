#!/usr/bin/env bash
# Checks for local use and GitHub Actions. A failing check exits non-zero.
# No API key and no CICIDS2017 download are required.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  export PATH="$ROOT/.venv/bin:$PATH"
fi

PYTHON_BIN="${PYTHON_BIN:-$(command -v python || command -v python3 || true)}"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "python or python3 is required" >&2
  exit 1
fi

"$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else "Python 3.11 or newer is required, got " + sys.version)'

export VERITY_ENVIRONMENT=local
export VERITY_LOG_LEVEL=WARNING
export VERITY_LLM_PROVIDER=template
export VERITY_LLM_API_KEY=
export VERITY_LLM_BASE_URL=
export VERITY_LLM_MODEL=
export VERITY_CORS_ORIGINS=
export VERITY_AUTO_CREATE_TABLES=false
export VERITY_HOST=127.0.0.1

run_install() {
  echo "== pip install -e .[dev] =="
  "$PYTHON_BIN" -m pip install --upgrade pip
  "$PYTHON_BIN" -m pip install -e ".[dev]"
}

run_pytest() {
  echo "== pytest =="
  "$PYTHON_BIN" -m pytest --tb=short
}

run_api() {
  echo "== API and integration tests =="
  "$PYTHON_BIN" -m pytest --tb=short tests/api tests/integration
}

run_ruff() {
  echo "== ruff check app tests scripts alembic =="
  "$PYTHON_BIN" -m ruff check app tests scripts alembic
}

run_format() {
  echo "== ruff format --check app tests scripts alembic =="
  "$PYTHON_BIN" -m ruff format --check app tests scripts alembic
}

run_mypy() {
  echo "== mypy app =="
  "$PYTHON_BIN" -m mypy app
}

_prepare_work() {
  local work="$1"
  mkdir -p "${work}/artifacts" "${work}/data" "${work}/logs"
  export VERITY_ARTIFACT_DIR="${work}/artifacts"
  export VERITY_DATA_DIR="${work}/data"
  export VERITY_LOG_DIR="${work}/logs"
}

_assert_tables() {
  local present="$1"
  "$PYTHON_BIN" - "$present" <<'PY'
import os
import sqlite3
import sys

present = sys.argv[1] == "yes"
url = os.environ["VERITY_DATABASE_URL"]
prefix = "sqlite:///"
if not url.startswith(prefix):
    raise SystemExit(f"expected a sqlite URL, got {url}")
path = url[len(prefix) :]
connection = sqlite3.connect(path)
names = {
    row[0]
    for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
}
required = {
    "datasets",
    "models",
    "alerts",
    "ground_truth",
    "investigations",
    "experiments",
}
if "alembic_version" not in names:
    raise SystemExit(f"alembic_version missing: {sorted(names)}")
found = required & names
if present and found != required:
    raise SystemExit(f"missing tables after upgrade: {sorted(required - names)}")
if not present and found:
    raise SystemExit(f"tables remained after downgrade: {sorted(found)}")
PY
}

_assert_revision() {
  local revision="$1"
  local present="$2"
  local current
  current="$("$PYTHON_BIN" -m alembic current 2>/dev/null || true)"
  if [[ "$present" == yes ]]; then
    if [[ "$current" != *"$revision"* ]]; then
      echo "database revision is not ${revision}: ${current:-empty}" >&2
      exit 1
    fi
  elif [[ "$current" == *"$revision"* ]]; then
    echo "revision ${revision} remained after downgrade: ${current}" >&2
    exit 1
  fi
}

run_migrations() {
  echo "== alembic upgrade, downgrade, upgrade on a clean database =="
  local work head_rev
  work="$(mktemp -d)"
  _prepare_work "$work"
  export VERITY_DATABASE_URL="sqlite:///${work}/migrate.db"
  head_rev="$("$PYTHON_BIN" -m alembic heads | awk 'NR==1 {print $1}')"
  if [[ -z "$head_rev" ]]; then
    echo "alembic heads produced no revision" >&2
    exit 1
  fi
  "$PYTHON_BIN" -m alembic upgrade head
  _assert_tables yes
  _assert_revision "$head_rev" yes
  "$PYTHON_BIN" -m alembic downgrade base
  _assert_tables no
  _assert_revision "$head_rev" no
  "$PYTHON_BIN" -m alembic upgrade head
  _assert_tables yes
  _assert_revision "$head_rev" yes
  rm -rf "$work"
}

run_startup() {
  echo "== application startup and health endpoints =="
  local work port pid
  work="$(mktemp -d)"
  port="${VERITY_CI_PORT:-8891}"
  pid=""
  _prepare_work "$work"
  export VERITY_DATABASE_URL="sqlite:///${work}/app.db"
  export VERITY_PORT="$port"
  export VERITY_AUTO_CREATE_TABLES=false

  cleanup_server() {
    if [[ -n "${pid}" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      pid=""
    fi
  }
  trap cleanup_server EXIT

  "$PYTHON_BIN" -m alembic upgrade head
  "$PYTHON_BIN" -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port "$port" \
    >"${work}/server.log" 2>&1 &
  pid=$!

  if ! "$PYTHON_BIN" - <<'PY'
import json
import os
import time
import urllib.error
import urllib.request

port = os.environ["VERITY_PORT"]
base = f"http://127.0.0.1:{port}"


def get(path: str) -> tuple[int, dict]:
    last = "no response"
    for _ in range(50):
        try:
            with urllib.request.urlopen(base + path, timeout=1) as response:
                body = json.loads(response.read().decode())
                return response.status, body
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = str(exc)
            time.sleep(0.2)
    raise SystemExit(f"{path} did not respond: {last}")


status, live = get("/api/v1/health/live")
if status != 200 or live.get("status") != "ok" or "database" in live:
    raise SystemExit(f"liveness failed: {status} {live}")
status, ready = get("/api/v1/health/ready")
if status != 200 or ready.get("database") != "ok" or ready.get("status") != "ok":
    raise SystemExit(f"readiness failed: {status} {ready}")
status, health = get("/api/v1/health")
if status != 200 or health.get("database") != "ok":
    raise SystemExit(f"health failed: {status} {health}")
print(f"startup ok {live.get('version')}")
PY
  then
    echo "server log:" >&2
    cat "${work}/server.log" >&2 || true
    cleanup_server
    rm -rf "$work"
    exit 1
  fi

  cleanup_server
  trap - EXIT
  rm -rf "$work"
}

target="${1:-all}"
case "$target" in
  install) run_install ;;
  pytest) run_pytest ;;
  api) run_api ;;
  ruff) run_ruff ;;
  format) run_format ;;
  mypy) run_mypy ;;
  migrations) run_migrations ;;
  startup) run_startup ;;
  all)
    run_install
    run_pytest
    run_api
    run_ruff
    run_format
    run_mypy
    run_migrations
    run_startup
    ;;
  *)
    echo "usage: scripts/ci.sh [all|install|pytest|api|ruff|format|mypy|migrations|startup]" >&2
    exit 2
    ;;
esac
