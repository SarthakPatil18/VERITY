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
| Documentation consistency | FAIL in this review. Corrected afterward. See Documentation correction. |
| PostgreSQL | BLOCKED in this review. PostgreSQL 16.16 was checked afterward. The pytest suite still uses SQLite. See PostgreSQL check. |
| GitHub-hosted Actions | NOT TESTED |
| Real CICIDS2017 files | NOT TESTED |
| Isotonic calibration fit | NOT TESTED in this review. Synthetic checks were added afterward. See Isotonic calibration. A comparison on real CICIDS2017 remains NOT TESTED |
| Docker image build | NOT TESTED |
| Frontend | Out of scope |

`scripts/ci.sh` exited 0. The documentation failure is a status-code contradiction, recorded below. It did not fail the test suite. A later edit corrected that contradiction. See Documentation correction.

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

`scripts/ci.sh` and `tests/integration/test_migrations.py` upgrade and downgrade revision `0001_initial` (`alembic/versions/0001_initial.py`) on SQLite. Downgrade drops `experiments`, `investigations`, `ground_truth`, `alerts`, `models`, and `datasets`. PostgreSQL was not migrated in this review. See BLOCKED. A later check did migrate PostgreSQL 16. See PostgreSQL check.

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

The executed method in this review is Platt scaling (`sigmoid`). Tests separate `raw_scores` from `calibrated_confidence`, reject non-finite scores, require two classes, and store both Brier scores. The investigation policy reads calibrated confidence. Isotonic regression is accepted by `ProbabilityCalibrator` and by `ModelTrainRequest`, and no test in this review fits it. That path was NOT TESTED here. A later synthetic check is recorded under Isotonic calibration. It does not use CICIDS2017.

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

Observed codes in this review: 200, 201, 400, 403, 404, 405, 413, 422, 500 path via the unhandled-error middleware test, and 503 for a failed health query. `tests/api/test_security.py` checks the error shape, secret-free database failures, oversize bodies, and malformed JSON. `RetrievalFailed` and `ExplanationError` are caught inside `InvestigationController` and stored on the investigation (`retrieval_failure`, `explanation_error`) instead of being returned as HTTP 502. No test in this run observed an HTTP 502 response. `model_not_ready` is raised by the loader and mapped to HTTP 409 by `VerityError`, and the HTTP mapping itself was not called in this review. A later test did call it. See Model artifact HTTP check.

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

This subsection is the finding at review time. The current wording is in Documentation correction.

The pages under `docs/` matched the code on the points this review compared: four conditions, the fidelity-gap formula, SQLite as the tested database, no authentication, no frontend, synthetic fixtures are not CICIDS2017 results, explanations run after the verdict, and the re-query cap of 2. `docs/project_context.md` is marked as the original brief. `AGENTS.md` does not assign work to numbered people.

Two statements disagreed:

- `docs/api.md` listed HTTP 502 as “Retrieval failed”. The OpenAPI map in `app/api/v1/router.py` used the same sentence.
- `InvestigationController` catches `RetrievalFailed` and `ExplanationError` and still returns the investigation. `docs/architecture.md` describes that stored `NEEDS_REVIEW` outcome. This review did not see an HTTP 502 from an investigation call.

`docs/api.md` also omitted HTTP 405, which the sweep received as `method_not_allowed`. `docs/explanation.md` uses 502 for the upstream language-model status that is retried. That sentence matches `app/integrations/llm/openai_compatible.py` and is not the contradiction.

## Documentation correction

The two contradictions above were corrected after this review, without changing investigation behavior.

A probe against a temporary SQLite file and the synthetic CSV observed:

- `DELETE /api/v1/health` and `PUT /api/v1/health` return HTTP 405 and `method_not_allowed`.
- When `DatasetEvidenceRetriever.initial` raises `RetrievalFailed`, `POST /api/v1/investigations` returns HTTP 201, `verdict` `NEEDS_REVIEW`, `decision_reason` `retrieval_failure`, and `error_code` `retrieval_failure`.
- When `ExplanationGenerator.generate` raises `ExplanationError`, the same route returns HTTP 201, keeps the classifier verdict, and sets `explanation_error`.
- If `InvestigationService.run` itself raises `RetrievalFailed`, the `VerityError` handler returns HTTP 502 and `retrieval_failed`. Current investigation and experiment code catch that exception before the handler.

`docs/api.md` now says that. The OpenAPI text in `app/api/v1/router.py` says the same for 502, and it documents 405. The 400, 409, and 500 descriptions were narrowed to the codes those handlers actually emit. HTTP 502 stays in the map because the exception classes and the handler still use it when the exception is not caught.

`tests/api/test_security.py::test_documented_status_codes_match_the_handlers` locks the OpenAPI text and the three HTTP outcomes. After that test was added, `pytest` collected 97 tests and exited 0. `ruff check`, `ruff format --check`, and `mypy app` were clean.

## Isotonic calibration

The 7:24 pm IST review listed isotonic calibration as NOT TESTED. That finding stays in the results table and under Calibration. The checks below were added afterward. They use synthetic frames in `tests/unit/test_isotonic_calibration.py`. They are not a CICIDS2017 result, and they do not rank isotonic regression against Platt scaling. The training default in `ModelTrainRequest` and `train_baseline` remains `sigmoid`.

On 8 December 2026, 9:13 pm IST, `pytest tests/unit/test_isotonic_calibration.py tests/api/test_model_not_ready.py` reported 9 passed. Eight of those are the isotonic tests. `pytest --collect-only` counted 106. The full suite then exited 0. `docs/training.md` states the same 20-row and 5-per-class floor, no fallback to Platt, and that the imbalance note is not a comparison. That page agrees with `app/models/calibration/calibrator.py` and `app/models/baseline/train.py` on those points.

| Later check | Status | What was observed |
| --- | --- | --- |
| Implementation | PASS | `ProbabilityCalibrator` fits isotonic regression on validation decision scores. Below the floor it raises `CalibrationError` and does not fall back to Platt |
| Eight synthetic tests | PASS | The file above. All eight passed in the 9:13 pm IST run |
| Validation-only fit | PASS | `test_isotonic_fit_uses_validation_rows_and_records_the_method` records `calibration_fit_split` `validation` and `calibration_rows` equal to the validation length. `test_repeated_isotonic_training_matches_and_ignores_the_test_split` changes the test split and the calibrator predictions stay the same. `n_rows_` stays the validation count |
| Minimum of 20 validation rows | PASS | `test_isotonic_refuses_too_few_validation_rows_and_platt_still_fits` uses 12 validation rows, 6 of each class. Isotonic raises `CalibrationError` matching `at least 20 validation rows`. The same frame still fits with `sigmoid` |
| Five rows of each class | PASS for the recorded floor and an exact-5 fit | `MIN_ISOTONIC_PER_CLASS` is 5. The successful fit stores `calibration_min_per_class` 5. `test_imbalanced_validation_stays_inside_probability_bounds` fits 5 malicious and 35 benign validation rows. `test_isotonic_refuses_a_single_validation_class` refuses a split with zero rows of one class |
| Probability bounds | PASS for the fitted outputs that were scored | Validation probabilities and a score grid from -8 to 8 stay in `[0, 1]`. Class probabilities on the validation rows sum to 1. The positive class on that grid is non-decreasing. Non-finite scores and labels are refused |
| Artifact save and load | PASS | `test_saved_isotonic_artifact_reloads_the_same_probabilities` writes a joblib file and loads the same probabilities |
| Calibration metadata | PASS | The saved metadata records the method, the validation split, the row count, the floors, and the validation class counts. Loading an artifact whose method disagrees with the metadata, or whose calibrator is not fit, raises `ModelNotReadyError` |

`test_isotonic_and_platt_keep_raw_scores_separate_on_the_same_split` trains both methods on one synthetic frame and one seed. The logistic coefficients match. `raw_scores` match `pipeline.predict_proba`. `calibrated_probabilities` match `calibrator.predict_proba` on the decision score. Both Brier scores lie in `[0, 1]`. The calibration note says the uncalibrated score is not a calibrated probability. The test does not assert which Brier score is smaller.

| Not checked | Status |
| --- | --- |
| Whether isotonic regression outperforms Platt scaling on real CICIDS2017 | NOT TESTED |
| Calibration quality on a real CICIDS2017 export | NOT TESTED |
| A calibration comparison on a real dataset | NOT TESTED |
| A validation split with both classes, at least 20 rows, and fewer than 5 rows of one class | NOT TESTED. `ProbabilityCalibrator.fit` refuses that input. No test in this file builds it |
| A fitted isotonic model that returns a probability outside `[0, 1]` | NOT TESTED. The scored outputs were inside the interval. The rejection branch in `predict_proba` was not executed |

## Model artifact HTTP check

Status of this later check: PASS for the HTTP cases in `tests/api/test_model_not_ready.py`. The same 9:13 pm IST run included that test, and it passed. The cases use the synthetic CSV. They do not use a CICIDS2017 model file. The injected `model_failure` path described at the end of this section remains NOT TESTED over HTTP.

A later pass called the FastAPI test client. There is no separate prediction route. With no model row, `GET /api/v1/models` returns `total: 0`. `POST /api/v1/models/evaluate`, `POST /api/v1/investigations`, and `POST /api/v1/experiments` with an unknown model id return HTTP 404 `not_found`. An empty evaluate id is also HTTP 404, because that request has no length limit. An empty investigation id and a 65-character experiment id are HTTP 422 `invalid_request`. No investigation row and no experiment row are inserted.

After a model is trained, deleting the joblib file, changing bytes without updating the stored digest, writing bytes that are not a joblib file while updating the digest, listing `source_ip` as a feature, reversing the feature order, setting schema version 99, saving an unfitted calibrator, and saving a calibrator method that disagrees with the metadata all return HTTP 409 `model_not_ready`. The body is `{"error": {"code", "message"}}`. The message does not include the artifact path or a traceback. The model row remains. Investigation and experiment counts stay at zero.

Restoring the original file and digest makes `POST /api/v1/models/evaluate` return HTTP 200 with a classification report, and `POST /api/v1/investigations` return HTTP 201 with a completed verdict. That creates one investigation row.

`tests/api/test_model_not_ready.py` covers those calls. After it was added, `pytest` collected 106 tests and exited 0. `ruff check`, `ruff format --check`, and `mypy app` were clean. Starlette still warns that `httpx` is deprecated.

The controller can still store `NEEDS_REVIEW` with `error_code` `model_failure` if prediction raises `ModelNotReadyError` after the investigation row exists. The current predictor does not raise that exception. The HTTP cases above fail while loading the artifact, before the row is inserted. A unit test injects a predictor that raises it. This pass did not add an HTTP case for that injected path.

## PostgreSQL check

The 7:24 pm IST review did not have `psql`, `pg_isready`, Docker, or the `psycopg` module. That BLOCKED finding stays above. SQLite remains the default in `Settings` and the database used by `tests/`.

On 8 December 2026, 9:19 pm IST, this machine installed PostgreSQL 16.16 (`postgresql-16` 16.16-0ubuntu0.24.04.1) and `psycopg` 3.3.10 into the existing virtual environment. `policy-rc.d` refused the package service start. `pg_ctlcluster 16 main start` started the server. `pg_isready -h 127.0.0.1 -p 5432` reported that it was accepting connections. Docker is still absent, so `docker compose` was not run. The optional `postgres` extra was not added to the default install.

A clean database `verity_pgcheck` was created and `alembic upgrade head` applied `0001_initial` with `PostgresqlImpl`. The six application tables and `alembic_version` were present. `create_all` on a second empty database produced the same column names. Observed PostgreSQL types include `varchar(64)` for dataset ids, `varchar(36)` for model, alert, and investigation ids, `json` for the JSON columns, `timestamp with time zone` for the timestamp columns, `boolean` for `is_calibrated`, and `double precision` for the float columns. Indexes were the primary-key indexes only. Constraints were those primary keys and the foreign keys in `0001_initial`. There is no extra unique constraint. Experiment fingerprint uniqueness stays in application code on both engines.

The same process then observed:

- A model row whose dataset id does not exist raises `IntegrityError`. After rollback the row is absent.
- `session_scope` discards a dataset insert when the block raises before commit.
- `InvestigationRepository.start` commits a `CREATED` investigation. A completed investigation row and an experiment row are visible from a new session. The timestamp read back is timezone-aware and matches the UTC instant that was written. `is_calibrated` comes back as `True`. JSON objects and lists round-trip. `calibrated_confidence` `0.91` round-trips. `InvestigationRepository.get` returns the verdict. `ExperimentRepository.find_by_fingerprint` returns the experiment.
- Four sessions insert four dataset rows.
- `GET /api/v1/health/ready` returns HTTP 200 and `database: ok`.
- Downgrade to base drops the six application tables, leaves `alembic_version`, and leaves a separately created `unrelated_keep` table. Upgrade to head recreates the six tables.

A second clean database, `verity_pgapi`, was migrated the same way. The FastAPI test client, with `auto_create_tables` false, ingested the synthetic CSV, trained the baseline, created an alert, and received HTTP 201 for `POST /api/v1/investigations` (`COMPLETED`, verdict `BENIGN`) and HTTP 201 for `POST /api/v1/experiments` (`COMPLETED`). A later read of each id returned the same stored record. The database then held 2 investigation rows and 1 experiment row. The extra investigation is the one the experiment created.

`pytest tests/integration` then exited 0. Those tests still open SQLite files. The full suite was not pointed at PostgreSQL.

SQLite-only connection behavior stays behind `url.startswith("sqlite")`: `PRAGMA foreign_keys`, `PRAGMA journal_mode=WAL`, `check_same_thread`, and `StaticPool` for an in-memory database. The PostgreSQL URL uses `pool_pre_ping` and did not require those statements.

## Remaining known issues

- The original review listed isotonic calibration as NOT TESTED. Synthetic checks were added later and are PASS. See Isotonic calibration. Whether isotonic regression outperforms Platt scaling on real CICIDS2017, and any real-dataset calibration comparison, remain NOT TESTED. The default remains Platt scaling.
- The original review did not call `model_not_ready` over HTTP. A later test did. See Model artifact HTTP check. An HTTP case for a predictor that raises `ModelNotReadyError` after the investigation row exists is still NOT TESTED.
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
