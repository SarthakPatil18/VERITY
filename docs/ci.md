# Continuous integration

`.github/workflows/ci.yml` runs `scripts/ci.sh` on every push, every pull request, and a manual `workflow_dispatch`. The job uses Python 3.12 on `ubuntu-latest`. `requires-python` is 3.11 or newer. CI runs 3.12 because that is the version this repository is developed on, and Ruff and mypy are configured for 3.12. A GitHub-hosted run of this workflow has not been observed from this environment.

The workflow token can read repository contents and cannot write them. Checkout does not leave the token in the workspace (`persist-credentials: false`). Action references are pinned to the commits that the `v4` and `v5` tags pointed at when this file was written. Pip downloads are cached from `pyproject.toml`. A newer commit on the same branch cancels the previous run. The latest run still has to pass every step.

The workflow does not read GitHub secrets and does not upload artifacts. `VERITY_LLM_PROVIDER` is `template`. `VERITY_LLM_API_KEY`, `VERITY_LLM_BASE_URL`, and `VERITY_LLM_MODEL` are empty. It does not download CICIDS2017. Tests use the synthetic CSVs under `tests/fixtures/`.

Each step below is required. A non-zero exit fails the job. Nothing is marked `continue-on-error`. The same commands are what `bash scripts/ci.sh` runs locally, in this order.

| Step | Command |
| --- | --- |
| Install | `python -m pip install --upgrade pip` and `python -m pip install -e ".[dev]"` |
| pytest | `python -m pytest --tb=short` |
| API integration | `python -m pytest --tb=short tests/api tests/integration` |
| Ruff lint | `python -m ruff check app tests scripts alembic` |
| Ruff format | `python -m ruff format --check app tests scripts alembic` |
| mypy | `python -m mypy app` |
| Alembic | `alembic upgrade head`, `alembic downgrade base`, `alembic upgrade head` on a new SQLite file. The database revision must match `alembic heads` after each upgrade and must not remain after downgrade |
| Startup and health | Uvicorn on a second new SQLite file, then `GET /api/v1/health/live`, `/health/ready`, and `/health`. The server log is printed only when startup fails |

Alembic and startup run with `VERITY_AUTO_CREATE_TABLES=false`, so startup uses the migrated schema. The migration check expects `datasets`, `models`, `alerts`, `ground_truth`, `investigations`, and `experiments` after upgrade, and expects those tables to be gone after downgrade. The temporary SQLite files are deleted. They are not uploaded.

Run the same sequence locally:

```bash
bash scripts/ci.sh
```

One check at a time: `bash scripts/ci.sh install`, `pytest`, `api`, `ruff`, `format`, `mypy`, `migrations`, or `startup`.

PostgreSQL is not part of this workflow. SQLite is the CI database.
