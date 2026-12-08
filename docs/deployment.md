# Local development and deployment

VERITY is one process. It does not use Kubernetes, Redis, Kafka, or a job queue. SQLite is the local database. PostgreSQL is the intended shared database. This environment did not have PostgreSQL or Docker, so the PostgreSQL path is unverified.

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
| Prepared flow frames (`flows.pkl`) and model files (`.joblib`) | `VERITY_ARTIFACT_DIR` |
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

## Compose

`docker-compose.yml` starts PostgreSQL 16 and the API. The image installs `.[postgres]` (`psycopg`) at build time. It does not copy `.env`, CSVs, or artifacts. The container entrypoint runs `alembic upgrade head` and then Uvicorn. Compose publishes the API on `127.0.0.1:8741` and mounts `./artifacts`, `./data`, and `./logs`. The database password in that file is a local default. Change it before the machine is shared.

The host directories must be writable by uid `10001`. The image was not built in this environment.

```bash
docker compose up --build
```

PostgreSQL compatibility of the schema has not been executed here. The models use `String`, `JSON`, `DateTime(timezone=True)`, and foreign keys. Dataset ids are 64 characters so a configured id fits in `VARCHAR(64)` as well as in SQLite. A future check is:

```bash
pip install -e ".[postgres]"
VERITY_DATABASE_URL=postgresql+psycopg://verity:verity@127.0.0.1:5432/verity alembic upgrade head
pytest
```
