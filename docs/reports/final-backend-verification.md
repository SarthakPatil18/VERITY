# Final backend verification

Independent check of the repository as it stood on 8 December 2026, 7:24 pm IST. Earlier audit numbers were not reused. The historical note in `docs/reports/backend-audit.md` still says 41 tests. This run collected 96.

Python 3.12.3. No application code was changed for this review. There is no frontend in the tree.

## Results

| Check | Status |
| --- | --- |
| Application startup | PASS |
| API health | PASS |
| All API routes | PASS |
| Database migrations | PASS |
| Database persistence | PASS |
| Dataset ingestion, synthetic fixtures | PASS |
| Data validation | PASS |
| Data leakage prevention | PASS |
| ML training | PASS |
| Calibration | PASS |
| Model loading | PASS |
| Evidence retrieval | PASS |
| Re-query budget | PASS |
| Investigation state transitions | PASS |
| Verdict persistence | PASS |
| Explanation read-only guarantees | PASS |
| Fidelity Gap calculation | PASS |
| All four experimental conditions | PASS |
| Experiment reproducibility | PASS |
| Error handling | PASS |
| Security controls | PASS |
| Logging | PASS |
| Configuration | PASS |
| CI workflow | PASS |
| Documentation consistency | FAIL |
| PostgreSQL | BLOCKED |
| GitHub-hosted Actions | NOT TESTED |
| Real CICIDS2017 files | NOT TESTED |
| Isotonic calibration fit | NOT TESTED |
| Docker image build | NOT TESTED |
| Frontend | Out of scope |

`scripts/ci.sh` exited 0. The documentation failure is a status-code contradiction, recorded below. It did not fail the test suite.

## Commands and output

### Full local CI

```text
bash scripts/ci.sh
```

Exit 0. Decisive lines:

```text
96 passed, 1 warning in 2.46s
All checks passed!
122 files already formatted
Success: no issues found in 94 source files
Running upgrade  -> 0001_initial, Initial schema.
Running downgrade 0001_initial -> , Initial schema.
Running upgrade  -> 0001_initial, Initial schema.
startup ok 0.1.0
```

The warning is `StarletteDeprecationWarning`: Starlette’s `TestClient` wants `httpx2` instead of `httpx`. The suite still passed. `httpx2` is not a project dependency.

The migration step created a temporary SQLite file, upgraded to `0001_initial`, asserted the six application tables plus `alembic_version`, downgraded to an empty application schema, and upgraded again. `scripts/ci.sh` deletes that directory.

Startup ran `uvicorn app.main:create_app --factory --host 127.0.0.1` on port 8891 against a second temporary SQLite file after `alembic upgrade head` and `VERITY_AUTO_CREATE_TABLES=false`. `GET /api/v1/health/live` returned `status: ok`, version `0.1.0`, and no `database` field. `GET /api/v1/health/ready` and `GET /api/v1/health` returned `database: ok`.

### Integration and API tests

```text
.venv/bin/python -m pytest tests/integration tests/api -q --tb=line -p no:warnings
```

Exit 0. Twenty-five tests, from `pytest --collect-only`:

| File | Tests |
| --- | --- |
| `tests/api/test_api.py` | 4 |
| `tests/api/test_security.py` | 10 |
| `tests/integration/test_database.py` | 4 |
| `tests/integration/test_lifecycle.py` | 6 |
| `tests/integration/test_migrations.py` | 1 |

### Route sweep on a synthetic dataset

A one-off `TestClient` against a temporary SQLite file and `tests/fixtures/synthetic.py` called the routes the suite does not all hit. Exit 0.

| Call | Status | Result |
| --- | --- | --- |
| `GET /` | 200 | `{"name":"VERITY","docs":"/docs","health":"/api/v1/health"}` |
| `GET /openapi.json` | 200 | OpenAPI 3.1.0, title VERITY |
| `GET /docs` | 200 | Swagger HTML |
| `GET /api/v1/health/live` | 200 | `status: ok`, version `0.1.0` |
| `GET /api/v1/health/ready` | 200 | `database: ok`, `environment: local` |
| `GET /api/v1/health` | 200 | `database: ok` |
| `GET /api/v1/datasets` | 200 | `total: 0` before ingest |
| `GET /api/v1/models` | 200 | `total: 0`, then `total: 1` after training |
| `GET /api/v1/experiments` | 200 | `total: 0` |
| `GET /api/v1/metrics` | 200 | definitions only, no experiment |
| `DELETE /api/v1/health` | 405 | `method_not_allowed` |
| `GET /api/v1/does-not-exist` | 404 | `not_found` |
| `POST /api/v1/datasets/synthetic/ingest` | 201 | `status: ingested`, content hash `97379b641ae82267` |
| `POST /api/v1/models/train` | 201 | model `74c30ad5-cfa0-4d54-815a-207a0ccebbdc`, version `1.d80edb61bb0b`, sigmoid |
| `POST /api/v1/models/evaluate` | 200 | `split: test`, `warning: null` |

OpenAPI paths, which match the routers under `app/api/v1/endpoints/`:

```text
POST /api/v1/alerts
GET  /api/v1/alerts/{alert_id}
GET  /api/v1/datasets
POST /api/v1/datasets/{dataset_id}/ingest
GET  /api/v1/datasets/{dataset_id}/status
GET  /api/v1/experiments
POST /api/v1/experiments
GET  /api/v1/experiments/{experiment_id}
GET  /api/v1/health
GET  /api/v1/health/live
GET  /api/v1/health/ready
POST /api/v1/investigations
GET  /api/v1/investigations/{investigation_id}
GET  /api/v1/metrics
GET  /api/v1/models
POST /api/v1/models/evaluate
POST /api/v1/models/train
```

`tests/api/test_api.py` covers alert create and fetch, investigation create and fetch, experiment create, list, and fetch, and metrics by experiment id. Those calls were not repeated in the sweep. `/redoc` and `/docs/oauth2-redirect` were not requested.

### Tools that are not on this machine

```text
psql: absent
pg_isready: absent
docker: absent
ModuleNotFoundError: No module named 'psycopg'
```

## Check notes

### Application startup — PASS

`scripts/ci.sh` started Uvicorn from `app.main:create_app` and received `startup ok 0.1.0`. `app/main.py` has no module-level app object. The factory is the entry point.

### API health — PASS

`tests/api/test_api.py::test_health` and the startup probe both saw live, ready, and health. A failed database check is covered by `tests/api/test_security.py::test_health_database_failure_does_not_return_the_url`, which expects HTTP 503 and no connection string.

### All API routes — PASS

Every path in the OpenAPI document was called, either by `tests/api/test_api.py` or by the sweep above, and returned the status in that table. There is no upload route and no authentication route.

### Database migrations — PASS

`scripts/ci.sh` and `tests/integration/test_migrations.py` upgrade and downgrade revision `0001_initial` (`alembic/versions/0001_initial.py`) on SQLite. Downgrade drops `experiments`, `investigations`, `ground_truth`, `alerts`, `models`, and `datasets`. PostgreSQL was not migrated. See BLOCKED.

### Database persistence — PASS

`tests/integration/test_database.py` checks foreign keys, rollback of a failed write, a new session seeing the committed investigation and experiment, and two sessions inserting distinct rows. The engine is SQLite.

### Dataset ingestion, synthetic fixtures — PASS

`tests/fixtures/synthetic.py` is the CSV. `test_dataset_model_alert_investigation_and_experiment` posts it to `/api/v1/datasets/synthetic/ingest` and expects HTTP 201. The sweep repeated that call. The response `source` defaults to the CICIDS2017 citation in `app/schemas/dataset.py` even when the file is synthetic. That string is a default label, not evidence that the published dataset was loaded.

### Data validation — PASS

Covered by `tests/unit/test_pipeline_edges.py` (empty file, header only, non-numeric and infinite cells, identifier columns), `tests/unit/test_dataset_and_model.py` (missing label), `tests/unit/test_foundation.py` (path traversal, ground-truth keys on an alert), and `tests/api/test_api.py::test_invalid_input` (HTTP 400 for `../`, HTTP 422 for a label and for mixed alert sources).

### Data leakage prevention — PASS

`test_prepare_is_reproducible_and_does_not_leak_groups` requires disjoint source-IP groups. `test_preprocessing_and_calibration_ignore_the_test_split` checks that the scaler’s `n_samples_seen_` equals the training count, that calibration uses the validation count, and that changing test labels does not change coefficients. `test_imputer_median_comes_from_training_rows_only` checks the imputer. `tests/unit/test_ground_truth_isolation.py` checks that investigation modules do not read labels. Retrieval tests assert returned records have no label fields.

### ML training — PASS

`ModelService.train` is called from the API test and from `tests/evaluation/test_experiment_framework.py`. The saved algorithm is class-weighted logistic regression. `test_preprocessing_and_calibration_ignore_the_test_split` asserts `class_weight == "balanced"`. No hyperparameter search is present in `app/models/baseline/train.py`.

### Calibration — PASS

The executed method is Platt scaling (`sigmoid`). Tests separate `raw_scores` from `calibrated_confidence`, reject non-finite scores, require two classes, and store both Brier scores. The investigation policy reads calibrated confidence. Isotonic regression is accepted by `ProbabilityCalibrator` and by `ModelTrainRequest`, and no test fits it. That path is NOT TESTED.

### Model loading — PASS

`test_artifact_hash_and_feature_list_are_checked` loads a joblib artifact, rejects a flipped hash, rejects a feature list that contains an identifier, and rejects a missing calibrator. `load_artifact` confines the path to the artifact directory (`app/models/artifacts/store.py`).

### Evidence retrieval — PASS

`tests/unit/test_evidence_and_policy.py` checks source, destination, conversation, and temporal relationships and asserts labels are absent. `tests/integration/test_lifecycle.py` runs two rounds against the real store, a single-flow case, a store with no IPs, and the oracle neighborhood. The operational re-query allow-list remains `same_source_ip` then `same_destination_ip` (`app/agents/requery/policy.py`).

### Re-query budget — PASS

`tests/unit/test_controller.py::test_budget_is_capped_at_two_even_if_the_caller_asks_for_more` requests more than two rounds. `ABSOLUTE_MAX_REQUERY_ROUNDS` in `app/core/constants.py` is 2, and `Settings` rejects a larger value. The API investigation test asserts `requery_rounds <= 2`.

### Investigation state transitions — PASS

`test_invalid_transition_is_refused_and_not_recorded` refuses an illegal edge and does not append it. The controller tests also cover high, low, borderline, missing endpoint, contradictory records, duplicate evidence, retrieval failure, and model failure. Legal edges are in `app/services/investigation_controller.py`.

### Verdict persistence — PASS

`test_explanation_failure_leaves_the_sql_verdict` commits a verdict and then fails the explanation. A new read still has the verdict. `test_explanation_failure_does_not_drop_the_verdict` covers the same rule in the controller. `VERDICT_FIELDS` is in `app/schemas/verdict.py`.

### Explanation read-only guarantees — PASS

`test_explanation_cannot_replace_score_or_verdict` and `test_explanation_input_rejects_mutation_and_a_verdict_field` reject a provider verdict. `test_prompt_wraps_evidence_as_untrusted_data` checks that the finished case sits outside `<untrusted_evidence>`. The default provider in these tests is `template`.

### Fidelity Gap calculation — PASS

`tests/evaluation/test_faithfulness.py::test_formula_matches_the_documented_definition` compares the computed gap with `FG = CFI - IFI` from `app/core/constants.py`. Further tests check direction, a missing median, an uncalibrated model, and missing citations. The formula is the project definition in `docs/decisions/0005-fidelity-gap.md`. These tests do not measure a language model.

### All four experimental conditions — PASS

`test_four_conditions_share_a_cohort_and_a_repeat_does_not_overwrite` runs `ml_baseline`, `oracle_retrieval`, `investigation_no_requery`, and `investigation_bounded_requery` on one synthetic cohort. The four runs share `cohort_sha256`. The oracle limitations text includes “not an accuracy upper bound”. Oracle mean re-query rounds are 0.

### Experiment reproducibility — PASS

The same test expects `ConflictError` with “left unchanged” on a second identical run, and a new row when `allow_repeat` is true. `test_cohort_is_stable_and_does_not_depend_on_row_order` and `test_prepare_is_reproducible_and_does_not_leak_groups` cover the cohort and the dataset split. The stored synthetic metrics are pipeline checks. They are not CICIDS2017 results.

### Error handling — PASS

Observed codes in this review: 200, 201, 400, 403, 404, 405, 413, 422, 500 path via the unhandled-error middleware test, and 503 for a failed health query. `tests/api/test_security.py` checks the error shape, secret-free database failures, oversize bodies, and malformed JSON. `RetrievalFailed` and `ExplanationError` are caught inside `InvestigationController` and stored on the investigation (`retrieval_failure`, `explanation_error`) instead of being returned as HTTP 502. No test in this run observed an HTTP 502 response. `model_not_ready` is raised by the loader and mapped to HTTP 409 by `VerityError`, and the HTTP mapping itself was not called in this review.

### Security controls — PASS

No authentication is implemented. `test_openapi_describes_the_unauthenticated_api` checks that the description says so. Tests reject `Sec-Fetch-Site: cross-site` on POST (HTTP 403), allow `same-origin`, reject a CSV symlink that leaves the data directory, and reject path traversal. CORS stays off when `VERITY_CORS_ORIGINS` is empty (`app/main.py`).

### Logging — PASS

`test_log_formatter_redacts_a_traceback` renders a log line that contains a `ghp_` token and a URL password and asserts both are absent and `[REDACTED]` is present. `test_secret_redaction_and_untrusted_text` covers the filter. Startup logs `settings.public_dict()`, which omits the API key (`app/core/config.py`).

### Configuration — PASS

`Settings` uses the `VERITY_` prefix. Defaults in `app/core/config.py` match `.env.example` for the database URL, directories, port 8741, host `127.0.0.1`, re-query cap 2, confidence 0.85 and 0.55, evidence caps, split fractions, seed 42, and the template provider. The CI script overrides the provider, clears the API key, and disables `create_all` for the migration and startup steps. Invalid bounds raise `ValueError` in the settings validators. A test that feeds every invalid value was not part of this run. The happy path and the startup override were.

### CI workflow — PASS

`.github/workflows/ci.yml` runs `bash scripts/ci.sh` for pytest, Ruff lint, Ruff format, mypy, Alembic, and startup, on Python 3.12, with `VERITY_LLM_PROVIDER=template` and an empty API key. That script was executed locally and exited 0. The workflow does not download CICIDS2017.

The GitHub-hosted runner was NOT TESTED. This review did not dispatch the workflow.

### Documentation consistency — FAIL

The pages under `docs/` match the code on the points this review compared: four conditions, the fidelity-gap formula, SQLite as the tested database, no authentication, no frontend, synthetic fixtures are not CICIDS2017 results, explanations run after the verdict, and the re-query cap of 2. `docs/project_context.md` is marked as the original brief. `AGENTS.md` does not assign work to numbered people.

Two statements disagree:

- `docs/api.md` lists HTTP 502 as “Retrieval failed”. The OpenAPI map in `app/api/v1/router.py` also documents 502.
- `InvestigationController` catches `RetrievalFailed` and `ExplanationError` and still returns the investigation. `docs/architecture.md` describes that stored `NEEDS_REVIEW` outcome. This review did not see an HTTP 502 from an investigation call.

`docs/api.md` also omits HTTP 405, which the sweep received as `method_not_allowed`. `docs/explanation.md` uses 502 for the upstream language-model status that is retried. That sentence matches `app/integrations/llm/openai_compatible.py` and is not the contradiction.

## Remaining known issues

- The HTTP 502 row in `docs/api.md` does not describe the investigation path that is implemented.
- Isotonic calibration is implemented and untested.
- The loader’s `model_not_ready` error was not driven through an HTTP request in this review.
- Starlette emits a deprecation warning for `httpx`. The tests pass.
- `docs/reports/backend-audit.md` is an older review. Its “41 passed” line is not the current count.
- Model files are joblib and frames are pickle. They execute on load. The loader refuses paths outside the artifact directory. That does not make the format safe for an untrusted upload.
- Ingest and training run inside the request. There is no job queue.
- The process does not authenticate callers.

## External dependencies

| Dependency | This review |
| --- | --- |
| SQLite | Used for migrations, persistence, API tests, and startup |
| PostgreSQL and `psycopg` | BLOCKED. `psql`, `pg_isready`, `docker`, and the `psycopg` module are absent |
| Docker image | NOT TESTED. The `Dockerfile` was not built |
| GitHub Actions runner | NOT TESTED |
| OpenAI-compatible HTTP provider | NOT TESTED against a live endpoint. Unit tests mock the client. The default provider is the template |
| CICIDS2017 archive | Not in the repository and not downloaded |
| `httpx2` | Not installed. The current `httpx` import still runs the suite |

## Dataset work still pending

- Place `GeneratedLabelledFlows` on disk under `VERITY_DATA_DIR` before a retrieval experiment. The files are not here.
- `MachineLearningCSV` can train a baseline only. It has no IP columns, so relational retrieval stays off.
- Run `scripts/inspect_dataset.py`, `scripts/train_baseline.py`, and `scripts/run_experiments.py` on that export before quoting any CICIDS2017 metric. Nothing in this review is such a metric.
- LANL is not loaded.

## Frontend

No frontend is implemented. This review did not start one and did not request a browser.
