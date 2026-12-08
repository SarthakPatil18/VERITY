# Final backend audit

Checked 8 December 2026, 10:12 pm IST. This review executed the commands below and read the current tree. It did not change application code, tests, or other documents. It did not build a container, did not run GitHub Actions, and did not point `pytest` at PostgreSQL.

Python was 3.12.3. Python 3.11 was not executed.

This is not a production-readiness claim. The API does not authenticate callers. The image was not built. A GitHub-hosted workflow run was not observed. Real CICIDS2017 results were not computed.

## Verdict

| Area | Item | Status |
| --- | --- | --- |
| Application | FastAPI startup | PASS |
| Application | API routes | PASS |
| Application | Request validation | PASS |
| Application | Response schemas | PASS |
| Application | Error handling | PASS |
| Application | OpenAPI documentation | PASS |
| Database | Models | PASS |
| Database | Relationships | PASS |
| Database | Migrations | PASS |
| Database | Transactions | PASS on SQLite |
| Database | Persistence | PASS on SQLite |
| Database | SQLite behavior | PASS |
| Database | PostgreSQL behavior | See the PostgreSQL section. Schema and constraints were executed. Application behavior was not. |
| Data | CSV ingestion | PASS on the synthetic fixture |
| Data | Column normalization | PASS |
| Data | Label normalization | PASS |
| Data | Missing values | PASS |
| Data | Feature validation | PASS |
| Data | Leakage prevention | PASS on the synthetic checks |
| Data | Dataset splitting | PASS on the synthetic checks |
| ML | Model training | PASS on synthetic data |
| ML | Calibration | PASS for the implemented Platt and isotonic paths |
| ML | Platt scaling | PASS |
| ML | Isotonic calibration | PASS for the checks below. Not a comparison with Platt. |
| ML | Model serialization | PASS |
| ML | Model loading | PASS |
| ML | Prediction consistency | PASS on synthetic repeats |
| Investigation | Evidence retrieval | PASS |
| Investigation | Evidence provenance | PASS |
| Investigation | Evidence sufficiency | PASS |
| Investigation | Re-query budget | PASS |
| Investigation | Investigation state transitions | PASS |
| Investigation | NEEDS_REVIEW behavior | PASS |
| Investigation | Verdict persistence | PASS on SQLite |
| Investigation | Explanation isolation | PASS |
| Research | Four experimental conditions | PASS on a synthetic cohort |
| Research | Experiment reproducibility | PASS for the recorded fingerprint and repeat checks |
| Research | Evaluation metrics | PASS as computed fields. No statistical test is implemented. |
| Research | Fidelity Gap | PASS for the formula and synthetic perturbations |
| Research | Experiment artifact preservation | PASS for the stored row and export. Binaries are not copied into an immutable bundle. |
| Engineering | Security | PASS for the controls the suite exercises. Authentication is absent by design. |
| Engineering | Logging | PASS |
| Engineering | Configuration | PASS |
| Engineering | Tests | PASS |
| Engineering | Ruff | PASS |
| Engineering | mypy | PASS |
| Engineering | CI | PASS for the local commands below. GitHub-hosted execution is NOT TESTED. |
| Engineering | Docker | BLOCKED. The daemon is not installed. The Dockerfile was not built. |
| Engineering | Documentation | FAIL |

## Commands and output

Working directory: the repository root. The virtual environment interpreter is `.venv/bin/python`.

### Suite, lint, types

```text
$ .venv/bin/python -m pytest --tb=line -q
........................................................................ [ 53%]
...............................................................          [100%]
PYTEST_EXIT:0

$ .venv/bin/python -m pytest --collect-only -q | awk ...
COLLECTED 135

$ .venv/bin/ruff check app tests scripts alembic
All checks passed!

$ .venv/bin/ruff format --check app tests scripts alembic
135 files already formatted

$ .venv/bin/mypy app
Success: no issues found in 97 source files
```

`pytest -q` did not print a `135 passed` line. The process exited 0 and collection counted 135 tests. No warning summary was printed.

### SQLite migrations and process startup

```text
$ bash scripts/ci.sh migrations
== alembic upgrade, downgrade, upgrade on a clean database ==
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, Initial schema.
INFO  [alembic.runtime.migration] Running upgrade 0001_initial -> 0002_experiment_fingerprint, Unique experiment fingerprint.
INFO  [alembic.runtime.migration] Running downgrade 0002_experiment_fingerprint -> 0001_initial, Unique experiment fingerprint.
INFO  [alembic.runtime.migration] Running downgrade 0001_initial -> , Initial schema.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, Initial schema.
INFO  [alembic.runtime.migration] Running upgrade 0001_initial -> 0002_experiment_fingerprint, Unique experiment fingerprint.

$ bash scripts/ci.sh startup
== application startup and health endpoints ==
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, Initial schema.
INFO  [alembic.runtime.migration] Running upgrade 0001_initial -> 0002_experiment_fingerprint, Unique experiment fingerprint.
startup ok 0.1.0
```

`scripts/ci.sh` sets `VERITY_AUTO_CREATE_TABLES=false`, `VERITY_LLM_PROVIDER=template`, and empty LLM key, base URL, and model. Startup uses the Uvicorn factory. There is no module-level `app` object: a temporary `TestClient` check printed `has_app_object False`.

This review did not run `bash scripts/ci.sh` as the single `all` target, which also runs `pip install`. The pytest, API-covering suite, Ruff, format, mypy, migration, and startup steps were run as the commands above.

### OpenAPI and error samples

A temporary SQLite application returned:

```text
openapi 200
title VERITY
version 0.1.0
paths 16
post /api/v1/alerts
get /api/v1/alerts/{alert_id}
get /api/v1/datasets
post /api/v1/datasets/{dataset_id}/ingest
get /api/v1/datasets/{dataset_id}/status
get,post /api/v1/experiments
get /api/v1/experiments/{experiment_id}
get /api/v1/health
get /api/v1/health/live
get /api/v1/health/ready
post /api/v1/investigations
get /api/v1/investigations/{investigation_id}
get /api/v1/metrics
get /api/v1/models
post /api/v1/models/evaluate
post /api/v1/models/train
live 200 {"status": "ok", "version": "0.1.0"}
missing 404 not_found
invalid 422 invalid_request
method 405 method_not_allowed
```

There is no `/predict` route. Prediction is inside `POST /api/v1/investigations` and `POST /api/v1/models/evaluate`.

### Environment probes

```text
$ .venv/bin/python -c 'import sys; print(sys.version)'
3.12.3 (main, Nov 25 2026, 18:13:16) [GCC 13.3.0]

$ command -v docker || echo 'docker: not found'
docker: not found

$ ls /var/run/docker.sock
ls: cannot access '/var/run/docker.sock': No such file or directory

$ pg_isready -h 127.0.0.1 -p 5432
127.0.0.1:5432 - accepting connections

$ .venv/bin/python -c 'import psycopg; print("psycopg", psycopg.__version__)'
psycopg 3.3.10
```

`psql` is `/usr/bin/psql`.

### PostgreSQL 16.16, this review

A new database `verity_final_audit` was created, migrated, downgraded, and migrated again with `VERITY_DATABASE_URL=postgresql+psycopg://postgres@/verity_final_audit` and `VERITY_AUTO_CREATE_TABLES=false`. The URL has no password; the local `postgres` role was used. The database was dropped after the check.

```text
PostgreSQL 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1) on x86_64-pc-linux-gnu, compiled by gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0, 64-bit

INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, Initial schema.
INFO  [alembic.runtime.migration] Running upgrade 0001_initial -> 0002_experiment_fingerprint, Unique experiment fingerprint.
 version_num
 0002_experiment_fingerprint

 relname
 alembic_version
 alerts
 datasets
 experiments
 ground_truth
 investigations
 models
```

Downgrade left only `alembic_version`. Upgrade restored `0002_experiment_fingerprint`.

Public constraints included primary keys on all six application tables and these foreign keys: `models_dataset_id_fkey`, `alerts_dataset_id_fkey`, `ground_truth_alert_id_fkey`, `investigations_alert_id_fkey`, `investigations_dataset_id_fkey`, `investigations_model_id_fkey`, `experiments_dataset_id_fkey`, `experiments_model_id_fkey`.

```text
uq_experiments_run_fingerprint | CREATE UNIQUE INDEX uq_experiments_run_fingerprint ON public.experiments USING btree (run_fingerprint)
```

A second insert of the same 64-character fingerprint returned:

```text
ERROR:  duplicate key value violates unique constraint "uq_experiments_run_fingerprint"
```

Two inserts with `run_fingerprint` NULL both succeeded (`e3` and `e4`). A model row whose `dataset_id` was `no-such-dataset` returned:

```text
ERROR:  insert or update on table "models" violates foreign key constraint "models_dataset_id_fkey"
```

What this does not show:

- `pytest` was not pointed at PostgreSQL. The 135 tests use SQLite.
- No HTTP investigation or experiment was run against PostgreSQL in this review.
- SQLAlchemy session rollback, explanation-after-verdict, and shutdown were not repeated on PostgreSQL.
- Docker Compose was not started.

Those gaps stay **NOT TESTED**. The schema and constraint commands above are the PostgreSQL behavior this review actually executed.

### Isotonic floor, this review

```text
REFUSED CalibrationError Isotonic calibration needs at least 20 validation rows and at least 5 rows of each class. Received 24 rows with class counts 20 and 4.
random_state_param False
```

The input was 24 finite scores and labels with counts 20 and 4. The default calibration method was not changed. scikit-learn `IsotonicRegression` on this install has no `random_state` parameter. `predict_proba` clips isotonic output to `[0, 1]` before the later range check, so this review did not observe that later `CalibrationError`. That branch is **NOT TESTED**.

## What the suite covers

The statuses above rely on exit code 0 for the whole suite, plus the direct commands. The relevant modules are:

- Application and errors: `tests/api/test_api.py`, `tests/api/test_security.py`, `tests/api/test_model_not_ready.py`.
- SQLite sessions, foreign keys, rollback, explanation after verdict, shutdown: `tests/integration/test_database.py`, `tests/integration/test_reliability.py`, `tests/integration/test_migrations.py`.
- CSV, columns, labels, medians, leakage, splits, Platt, artifacts: `tests/unit/test_foundation.py`, `tests/unit/test_pipeline_edges.py`, `tests/unit/test_dataset_and_model.py`.
- Isotonic fit, reload, and separation from Platt: `tests/unit/test_isotonic_calibration.py`.
- Retrieval, sufficiency, budget of 2, state refusal, `NEEDS_REVIEW`, explanation isolation: `tests/unit/test_controller.py`, `tests/unit/test_evidence_and_policy.py`, `tests/integration/test_lifecycle.py`.
- Four conditions, fingerprint, provenance, export: `tests/evaluation/test_experiment_framework.py`, `tests/evaluation/test_experiment_export.py`.
- Fidelity Gap formula and perturbations: `tests/evaluation/test_faithfulness.py`.
- Logs without secrets or flow text: `tests/unit/test_observability.py`.
- Dockerfile and Compose text, not an image build: `tests/unit/test_deployment_config.py`.

Synthetic fixtures check the pipeline. They are not CICIDS2017 results. No accuracy, latency, or fidelity number from a published dataset is reported here.

Investigation retrieval failure is stored as `NEEDS_REVIEW` and HTTP 201 when the controller catches it. HTTP 502 is documented for `retrieval_failed` or `explanation_failed` only when that exception reaches the handler. This review did not send a request that produced HTTP 502. That status path is **NOT TESTED** as a live response. The OpenAPI text for 502 was present in `app/api/v1/router.py`.

## Engineering notes

Security controls exercised by the suite include the error envelope, cross-site rejection, request-size limit, CSV path confinement, secret redaction, owner-only artifact files, and explanation text that cannot set a verdict. The OpenAPI description states that callers are not authenticated. Joblib still loads a model artifact whose digest matches. A matching digest does not make that load safe against a malicious artifact file. Dataset frames are CSV; the loader refuses a pickle name and a pickle payload prefix.

Logging emits one JSON line per event, drops secret-like and evidence fields, and records `NEEDS_REVIEW` as an expected outcome. Configuration uses the `VERITY_` prefix. Startup logged `environment`, `database`, `llm_provider`, `max_requery_rounds` 2, `finalize_confidence` 0.85, and `review_confidence` 0.55, and did not log an API key.

`.github/workflows/ci.yml` triggers on push, pull request, and workflow dispatch, sets `permissions: contents: read`, and calls `bash scripts/ci.sh` for install, pytest, API tests, Ruff, format, mypy, migrations, and startup. Actions are pinned to commit SHAs. This environment did not execute that workflow on a GitHub runner. Hosted CI is **NOT TESTED**.

`Dockerfile` uses `python:3.12-slim-bookworm`, user id 10001, hashed requirement files, no `VERITY_DATABASE_URL` and no API key in the image, and a readiness check for `/api/v1/health/ready`. Because `docker` is absent, none of that was built or started. Docker execution is **BLOCKED**.

## Documentation failure

`docs/database.md` and `docs/deployment.md` say PostgreSQL 16.16 accepted the schema. This review also migrated PostgreSQL 16.16. These sentences are false:

- `README.md`: "A PostgreSQL URL is accepted by the settings and has not been executed in this workspace."
- `README.md`: "PostgreSQL itself has not been executed in this workspace."
- `docs/operations.md`: "PostgreSQL is not verified here."
- `docs/operations.md`: "PostgreSQL has not been executed in this workspace."

That contradiction is why Documentation is **FAIL**. This audit did not edit those files.

## Remaining limits

- No authentication, and no production SOC claim.
- Docker image not built. GitHub Actions not observed. Python 3.11 not executed.
- `pytest` remains on SQLite.
- No real CICIDS2017 evaluation in this review.
- No confidence interval, bootstrap, or significance test is implemented. Shared source addresses mean case-level intervals would not match the split.
- Oracle retrieval is an evidence-context bound, not an accuracy bound.
- The default calibrator remains sigmoid. The isotonic check does not rank the two methods.
- Experiment preservation is the database row, hashes, and the JSON export. The export does not copy the CSV frame or the joblib file into a separate bundle.
- The probability-outside-range branch after isotonic clipping was not observed.
