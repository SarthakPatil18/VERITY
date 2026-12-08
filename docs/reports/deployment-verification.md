# Deployment verification

Checked: 8 December 2026, 9:42 pm IST.

The container layout was reviewed and updated. The image was not built. This environment has no Docker client and no Docker socket, so startup, database connectivity, artifact access, and API health were not observed inside a container.

## Docker limitation

```text
$ command -v docker
docker: command not found

$ ls -la /var/run/docker.sock
ls: cannot access '/var/run/docker.sock': No such file or directory
```

`podman` is also absent. No image was built, tagged, or started. Do not treat the commands below as results from this machine.

## What the image and Compose file now specify

The image is one API process. It does not add Redis, Kafka, Kubernetes, or another service.

| Requirement | Configuration |
| --- | --- |
| Non-root user | `USER verity`, uid `10001` |
| Reproducible install | `pip install --require-hashes` of `requirements/build.txt` and `requirements/runtime.txt`, then `pip install --no-deps --no-build-isolation .` |
| Secrets | No database password, API key, `.env`, dataset, or model is copied. `.dockerignore` excludes `.env`, `artifacts`, `data`, and `logs` |
| Environment | `VERITY_HOST`, `VERITY_PORT`, `VERITY_ARTIFACT_DIR`, `VERITY_DATA_DIR`, `VERITY_LOG_DIR`, `VERITY_AUTO_CREATE_TABLES=false`, `VERITY_LLM_PROVIDER=template`. `VERITY_DATABASE_URL` is set by Compose at runtime |
| Dataset storage | Host `./data` mounted at `/app/data` |
| Model and frame storage | Host `./artifacts` mounted at `/app/artifacts` |
| Logs | Host `./logs` mounted at `/app/logs` |
| Database | Compose service `db` (`postgres:16-alpine`), volume `verity_pg`, URL `postgresql+psycopg://...@db:5432/...`. The password is `VERITY_POSTGRES_PASSWORD` and Compose refuses to start if it is unset. The database port is not published |
| Health | Image `HEALTHCHECK` and the Compose check both call `GET /api/v1/health/ready` |
| Startup | `scripts/docker_entrypoint.py` checks the three storage directories are writable, runs `alembic upgrade head`, and replaces the process with Uvicorn. A migration error is redacted |

The hashed runtime file pins the versions already installed for the test suite, including FastAPI 0.165.2, Starlette 1.10.0, httpx 0.29.0, and psycopg 3.3.10 with `psycopg-binary`. `httpx2` stays in the `dev` extra and is not in the image. `pip install --require-hashes --dry-run -r requirements/runtime.txt -r requirements/build.txt` accepted that set. It did not download a new resolver result because those distributions were already installed in the virtual environment.

## Checks that ran here

`tests/unit/test_deployment_config.py` reads the Dockerfile, the lock files, and Compose. It does not start a container. It also checks that an unwritable directory stops the entrypoint and that a migration error containing `postgresql://verity:s3cret@db:5432/verity` does not keep the password.

After the deployment edits:

| Check | Result |
| --- | --- |
| `ruff check app tests scripts` | All checks passed |
| `ruff format --check app tests scripts alembic` | 131 files already formatted |
| `mypy app` | No issues in 96 source files |
| `pytest` | 127 tests collected, exit 0. No warning summary |

Those checks do not replace a container run.

## Commands when Docker is available

Development, without a container:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
```

One-host API and PostgreSQL:

```bash
export VERITY_POSTGRES_PASSWORD='replace-with-a-url-safe-password'
export VERITY_POSTGRES_USER=verity
export VERITY_POSTGRES_DB=verity
mkdir -p artifacts data logs
sudo chown -R 10001:10001 artifacts data logs
docker compose up --build
```

Then, only after those containers are running:

```bash
curl -sS http://127.0.0.1:8741/api/v1/health/live
curl -sS http://127.0.0.1:8741/api/v1/health/ready
docker compose exec db pg_isready -U verity -d verity
docker compose exec api python -c "from pathlib import Path; path = Path('/app/artifacts') / 'write-probe.txt'; path.write_text('ok', encoding='utf-8'); print(path.read_text(encoding='utf-8')); path.unlink()"
```

`/health/live` should return HTTP 200 without querying the database. `/health/ready` should return HTTP 200 and `"database": "ok"` only when `SELECT 1` succeeds. `pg_isready` should report that it is accepting connections. The probe should print `ok` and delete the file. A failure of the artifact mount shows up as the entrypoint exiting with `Directory is not writable`.

`docker compose down` keeps the database volume and the host directories. `docker compose down -v` deletes the database volume.
