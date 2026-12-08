# Continuous integration

`.github/workflows/ci.yml` runs the backend checks on pushes and pull requests. The job uses Python 3.12, which is the version this repository is developed on (`requires-python` is 3.11 or newer). Pip downloads are cached from `pyproject.toml`.

The workflow does not read GitHub secrets. `VERITY_LLM_PROVIDER` is `template` and `VERITY_LLM_API_KEY` is empty. It does not download CICIDS2017. Tests use the synthetic CSVs under `tests/fixtures/`.

Each step below is required. A non-zero exit fails the job. Nothing is marked `continue-on-error`.

| Step | Command |
| --- | --- |
| pytest | `python -m pytest` |
| Ruff lint | `python -m ruff check app tests scripts alembic` |
| Ruff format | `python -m ruff format --check app tests scripts alembic` |
| mypy | `python -m mypy app` |
| Alembic | `alembic upgrade head`, `alembic downgrade base`, `alembic upgrade head` on a new SQLite file |
| Startup and health | Uvicorn on a second new SQLite file, then `GET /api/v1/health/live`, `/health/ready`, and `/health` |

Alembic runs with `VERITY_AUTO_CREATE_TABLES=false`, so startup uses the migrated schema. The migration check expects `datasets`, `models`, `alerts`, `ground_truth`, `investigations`, and `experiments` after upgrade, and expects those tables to be gone after downgrade.

Run the same sequence locally:

```bash
bash scripts/ci.sh
```

One check at a time: `bash scripts/ci.sh pytest`, `ruff`, `format`, `mypy`, `migrations`, or `startup`.

PostgreSQL is not part of this workflow. SQLite is the CI database.
