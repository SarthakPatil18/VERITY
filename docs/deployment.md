# Local development and deployment

VERITY is one process. It does not use Kubernetes, Redis, Kafka, or a job queue. SQLite is the local database. PostgreSQL is the shared database used by the container. The API does not authenticate callers. The container layout is one host, not a production SOC control.

## Local workflow

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
```

`VERITY_AUTO_CREATE_TABLES` defaults to true, so a SQLite file is also created on startup. Use Alembic when the schema should be migration-managed, and set `VERITY_AUTO_CREATE_TABLES=false` in that case. `alembic downgrade base` drops only the six application tables from revision `0001_initial`.

Settings come from the environment and from `.env`. The prefix is `VERITY_`. `.env` is not committed. The API key is never written into an image or into `public_dict()`.

## What is stored where

| Data | Location |
| --- | --- |
| Dataset, model, alert, ground truth, investigation, and experiment rows | `VERITY_DATABASE_URL` |
| Prepared flow frames (`flows.csv`) and model files (`.joblib`) | `VERITY_ARTIFACT_DIR` |
| Source CSVs | `VERITY_DATA_DIR` |
| Log file | `VERITY_LOG_DIR/verity.log` |

The database does not hold the CSV or the model binary. Both directories must survive a restart. SQLite uses a file under `artifacts/` by default, so that directory has to be writable and backed up with the frames. A delete of `artifacts/` removes the frames even if the database rows remain.

SQLite connections enable foreign keys and, for a file database, WAL. The pool waits up to 30 seconds on a lock. A non-SQLite URL uses `pool_pre_ping`. The process disposes the engine on shutdown.

Each repository method commits its own change. An explanation failure after `save_verdict` leaves the verdict row in place. `session_scope` rolls back a failed script transaction and always closes the session.

## Checks

| Path | Meaning |
| --- | --- |
| `GET /api/v1/health/live` | The process is up. It does not touch the database. |
| `GET /api/v1/health/ready` | `SELECT 1` succeeded. HTTP 503 when it did not. |
| `GET /api/v1/health` | Same database check as readiness. |

## One-host container

`docker-compose.yml` starts PostgreSQL 16 and the API. The image installs the hashed files `requirements/build.txt` and `requirements/runtime.txt`, then the application with `--no-deps`. It does not copy `.env`, CSVs, artifacts, or a database password. The entrypoint checks that the artifact, data, and log directories are writable, runs `alembic upgrade head`, and replaces itself with Uvicorn. A migration error is redacted before it is printed.

Compose publishes the API on `127.0.0.1:8741`. PostgreSQL has no published host port. These mounts survive a container restart:

| Mount | Container path | Contents |
| --- | --- | --- |
| `./artifacts` | `/app/artifacts` | `flows.csv` frames and `.joblib` models |
| `./data` | `/app/data` | Source CSVs the API is allowed to read |
| `./logs` | `/app/logs` | `verity.log` |
| volume `verity_pg` | `/var/lib/postgresql/data` | PostgreSQL data |

The API user is uid `10001`. The host directories must be writable by that user. The database password is `VERITY_POSTGRES_PASSWORD`. Compose refuses to start when it is unset. Keep the password URL-safe. Do not put it in the image or in a committed file.

```bash
export VERITY_POSTGRES_PASSWORD='replace-with-a-url-safe-password'
export VERITY_POSTGRES_USER=verity
export VERITY_POSTGRES_DB=verity
mkdir -p artifacts data logs
sudo chown -R 10001:10001 artifacts data logs
docker compose up --build
```

After the API health check is passing:

```bash
curl -sS http://127.0.0.1:8741/api/v1/health/live
curl -sS http://127.0.0.1:8741/api/v1/health/ready
docker compose exec db pg_isready -U verity -d verity
docker compose exec api python -c "from pathlib import Path; path = Path('/app/artifacts') / 'write-probe.txt'; path.write_text('ok', encoding='utf-8'); print(path.read_text(encoding='utf-8')); path.unlink()"
```

`/health/live` does not touch the database. `/health/ready` runs `SELECT 1` and returns HTTP 503 when that fails. The write probe confirms the model-artifact directory is writable, then removes the probe file.

Stop and remove the containers with `docker compose down`. The named database volume and the host directories remain. `docker compose down -v` deletes the database volume.

The image was not built in this environment. `docker` was not installed and `/var/run/docker.sock` was absent. See [the deployment verification report](reports/deployment-verification.md).

The models use `String`, `JSON`, `DateTime(timezone=True)`, and foreign keys. Dataset ids are 64 characters so a configured id fits in `VARCHAR(64)` as well as in SQLite. PostgreSQL 16.16 accepted this schema on 8 December 2026. The Docker image was not built, and `pytest` was not pointed at PostgreSQL. Repeat the schema check with:

```bash
pip install -e ".[postgres]"
VERITY_DATABASE_URL=postgresql+psycopg://verity:verity@127.0.0.1:5432/verity alembic upgrade head
VERITY_DATABASE_URL=postgresql+psycopg://verity:verity@127.0.0.1:5432/verity alembic downgrade base
VERITY_DATABASE_URL=postgresql+psycopg://verity:verity@127.0.0.1:5432/verity alembic upgrade head
```

`pytest` keeps its SQLite files. Pointing `VERITY_DATABASE_URL` at PostgreSQL does not retarget those tests. The 9:19 pm IST check used empty databases named `verity_pgcheck` and `verity_pgapi`, not the Compose database name above.
