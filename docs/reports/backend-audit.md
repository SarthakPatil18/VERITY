# VERITY backend audit

Read-only review of the implemented research backend. Application code was not changed.

Audit date: 8 December 2026, evening IST.

Scope: architecture, API, persistence, data pipeline, leakage controls, model and calibration, evidence and re-query, investigation controller, verdicts, explanations, fidelity gap, experiments, reproducibility, security, errors, logging, configuration, tests, documentation, and deployment readiness.

Sources read: `AGENTS.md`, `README.md`, `docs/architecture.md`, `docs/api.md`, `docs/dataset.md`, `docs/research_methodology.md`, `docs/experiment_protocol.md`, `docs/decisions/0001` through `0008`, and the implementation under `app/`, `tests/`, `scripts/`, and `alembic/`. `docs/project_context.md` was compared with the implemented contract. It is the original brief, not a description of the code that shipped.

## Checks run

| Check | Result |
| --- | --- |
| `pytest` | 41 passed |
| `ruff check app tests scripts alembic` | Clean |
| `ruff format --check app tests scripts alembic` | 113 files already formatted |
| `mypy app` | Clean. One note: `_assess` in `app/services/investigation_controller.py` is untyped, so its body is not type-checked |
| `alembic upgrade head` on a fresh SQLite file | Revision `0001_initial` |
| `alembic current` | `0001_initial (head)` |

pytest emitted a Starlette deprecation warning that `TestClient` still imports `httpx` rather than `httpx2`. The suite passed. No application change was made for that warning.

PostgreSQL was not started. The full CICIDS2017 export is not in the repository, so no claim below depends on a number from that dataset.

## Verdict

The backend matches the engineering contract in `AGENTS.md` for a local research service. The four conditions exist in code. Labels are kept off the retriever and the re-query policy. The re-query cap is enforced in the controller. Verdicts are committed before explanation. Calibration is separate from raw scores. The fidelity gap matches ADR 0005 and is covered by a directional test.

It is not a production SOC service. That limit is already written down. The gaps below are the ones that still matter for research integrity, schema evolution, and any later move off localhost.

## What is in place

| Area | Status | Where it lives |
| --- | --- | --- |
| Modular monolith, thin routes, services, controller | WORKING | `app/api/`, `app/services/`, `app/agents/` |
| Versioned API and OpenAPI | WORKING | `app/api/v1/router.py`, `app/main.py` |
| Consistent error body, validation details without the raw input | WORKING | `app/api/errors.py` |
| Cross-site POST rejection when `Sec-Fetch-Site` is present and not `same-origin` or `none` | WORKING | `app/api/middleware.py`, covered by `tests/api/test_api.py` |
| Environment settings, `.env.example`, API key omitted from `public_dict` | WORKING | `app/core/config.py` |
| CICFlowMeter load, duplicate header, `CWE` alias, binary labels | WORKING | `app/data/columns.py`, `app/data/loaders/cicids2017.py`, `app/data/preprocessing/clean.py` |
| Source-IP group split, row fallback marked not session-aware | WORKING | `app/data/preprocessing/split.py` |
| Imputer, scaler, and classifier fit on train; Platt or isotonic fit on validation; test used only for the stored report | WORKING | `app/models/baseline/train.py` |
| Raw scores and calibrated confidence are different fields; uncalibrated investigation returns `NEEDS_REVIEW` | WORKING | `app/models/prediction/service.py`, `app/agents/reasoning/policy.py` |
| Evidence from source IP, destination IP, conversation, and a time window; no invented host or user logs | WORKING | `app/data/evidence_store/store.py` |
| Public evidence records cannot carry label fields | WORKING | `app/schemas/evidence.py` (`extra="forbid"`), `EvidenceStore.public_record` |
| Retrieval pool for an investigation is the alert's split | WORKING | `app/services/investigation_service.py` |
| Two-round cap, duplicate-action stop, empty retrieval, model failure, explanation failure | WORKING | `app/services/investigation_controller.py`, `tests/unit/test_controller.py` |
| Verdict commit before explanation; explanation failure leaves the verdict | WORKING | `InvestigationRepository.save_verdict`, controller `_close` |
| Four condition names on the API | WORKING | `app/schemas/experiment.py` |
| Fidelity gap `FG = CFI - IFI`, with a formula test and a direction test | WORKING | `app/evaluation/faithfulness.py`, `tests/evaluation/test_faithfulness.py` |
| Experiment metrics computed from the run, including a partial-run limitation | WORKING | `app/services/experiment_service.py`, `app/evaluation/metrics.py` |
| Ground truth joined after the controller returns | WORKING | `GroundTruthRepository`, `ExperimentService.run` |

## Findings

### F1. No authentication, and the process will do real work for any local caller

- Status: PARTIAL
- Severity: High if the port is reachable beyond the operator. Accepted for the documented local-research scope.
- Path: `app/main.py`, `docs/decisions/0006-local-research-security.md`
- The API ingests datasets, trains models, and reads investigation records with no caller check. The default bind is `127.0.0.1`. CORS is off unless `VERITY_CORS_ORIGINS` is set, and credentials are not allowed. A missing `Sec-Fetch-Site` header is allowed, which is safe only because the service has no cookie session.
- Recommended fix: keep the bind on localhost until a deployment design exists. Do not put this process on a shared network as a triage service. Authentication is a product decision, not a gap inside the research workflow.
- Without CICIDS2017: yes.

### F2. The only migration creates and destroys the whole schema

- Status: PARTIAL
- Severity: Medium
- Path: `alembic/versions/0001_initial.py`
- `upgrade` calls `Base.metadata.create_all`. `downgrade` calls `Base.metadata.drop_all`. The first upgrade matches the models, which the test checks by table name. A later column change will not alter an existing database, because `create_all` does not migrate. A downgrade deletes every table, including investigations and experiments.
- Recommended fix: add a new revision for any table change, with explicit `add_column` or equivalent operations. Make downgrade drop only what that revision created, or refuse downgrade in the research database. Extend `tests/integration/test_migrations.py` to compare column names, not only table names.
- Without CICIDS2017: yes.

### F3. PostgreSQL is the stated shared database and has not been executed here

- Status: NEEDS VERIFICATION
- Severity: Medium
- Path: `app/storage/database.py`, `app/storage/tables.py`
- The models use portable types (`String`, `JSON`, `DateTime(timezone=True)`). SQLite enables foreign keys. Nothing in this audit started PostgreSQL, so timezone round-trips, JSON, and Alembic on that engine are unverified.
- Recommended fix: run `alembic upgrade head` and `pytest` against a disposable PostgreSQL database before describing the shared deployment as tested.
- Without CICIDS2017: yes. A database is required. The dataset is not.

### F4. The oracle condition is implemented and not locked by a test

- Status: PARTIAL
- Severity: Medium
- Path: `app/agents/retrieval/retriever.py` (`neighborhood`), `app/services/investigation_controller.py` (the `oracle_retrieval` branch)
- The code fetches `same_source_ip`, `same_destination_ip`, `same_conversation`, and `temporal_neighborhood`, deduplicates, caps the result, and does not read labels. The policy then runs with re-query disabled. `tests/` contains no `oracle_retrieval` case. `temporal_neighborhood` has no direct test either. `investigation_no_requery` has a unit test. `ml_baseline` is in the API test. `investigation_bounded_requery` is in the lifecycle test.
- Recommended fix: one synthetic test that runs the oracle through the controller, checks that the evidence ids are the real neighbors, checks that no label field is present, and checks that `requery_rounds` stays 0. A second assertion can cover the time window on the store.
- Without CICIDS2017: yes. `tests/fixtures/synthetic.py` is enough.

### F5. The optional language-model prompt puts the verdict inside the untrusted block

- Status: PARTIAL
- Severity: Medium for `openai_compatible`. Not used by the default `template` provider.
- Path: `app/integrations/llm/schemas.py`
- Evidence text is sanitized and the closing delimiter is stripped. The system instruction says not to follow instructions inside `<untrusted_evidence>`. The same tag also wraps the verdict, the scores, and the feature contributions. A model that treats the whole block as untrusted data can ignore the verdict it is supposed to explain. A model that treats the block as instructions can follow text from a flow field.
- Recommended fix: keep the verdict, scores, and allowed feature names outside the tag. Put only retrieved field values inside it. The provider tests in `tests/unit/test_explanation_provider.py` should assert that split.
- Without CICIDS2017: yes.

### F6. Log redaction does not cover every token shape

- Status: PARTIAL
- Severity: Low
- Path: `app/core/logging.py`
- The filter rewrites `sk-...` keys, `api_key=` assignments, and `Authorization: Bearer` assignments in log messages and tuple arguments. A token in another shape, or a secret only present in an exception traceback (`logger.exception`), is not rewritten. The explanation provider itself raises a fixed message and does not log the key. The gap is the filter, not the provider.
- Recommended fix: redact additional token prefixes if they will ever be logged, and avoid `logger.exception` on exceptions that may chain an HTTP response. Do not log request headers.
- Without CICIDS2017: yes.

### F7. Artifact files are pickle payloads

- Status: PARTIAL
- Severity: Medium on a machine where another user can write `VERITY_ARTIFACT_DIR`. Low for a single operator.
- Path: `app/models/artifacts/store.py`, `app/services/dataset_cache.py`
- Models are `joblib` files. Frames are `DataFrame.to_pickle`. Both loaders resolve the path under the artifact root and then deserialize. The HTTP API does not accept an artifact upload. Replacing a file on disk is enough to run code at the next prediction or ingest read.
- Recommended fix: keep the artifact directory writable only by the operator. Do not add an upload route for these files. A later format change (for example a non-executable table format) is a separate design choice.
- Without CICIDS2017: yes.

### F8. Ingest and training run inside the request

- Status: WORKING on the synthetic fixture. NEEDS VERIFICATION on the full CICIDS2017 export.
- Severity: Medium once the real files are used.
- Path: `app/services/dataset_service.py`, `app/services/model_service.py`, `app/api/v1/endpoints/datasets.py`, `app/api/v1/endpoints/models.py`
- There is no job queue, by design. A full-export ingest or fit holds a worker until it finishes. The file-size cap is 2 GB. The code path is tested on a small CSV. Wall-clock time, memory, and client timeouts on the published CSVs have not been measured in this audit.
- Recommended fix: measure one ingest and one training run on `GeneratedLabelledFlows` and record the time and peak memory in the experiment notes. Raise the client timeout, or keep training on the CLI (`scripts/train_baseline.py`), before calling the HTTP route with the full export. Do not add a queue unless that measurement shows the request cannot finish.
- Without CICIDS2017: the code can be reviewed. The duration cannot.

### F9. The preserved project brief disagrees with the implementation

- Status: PARTIAL
- Severity: Low
- Path: `docs/project_context.md`, compared with `AGENTS.md` and `docs/decisions/0002-single-flow-score.md`
- The brief still lists XGBoost as a planned model and a React dashboard as upcoming. The code trains class-weighted logistic regression and has no frontend. `AGENTS.md` is the contract for the code. A reader who starts at `docs/project_context.md` can think those items already exist or are still required for the first result.
- Recommended fix: a short note at the top of `docs/project_context.md` stating that it is the original brief and that `AGENTS.md` describes the backend that was built.
- Without CICIDS2017: yes.

### F10. Health failures are not logged

- Status: PARTIAL
- Severity: Low
- Path: `app/api/v1/endpoints/health.py`
- A failed `SELECT 1` returns HTTP 503 and `database: unavailable`. The exception is discarded, so the log does not say why the check failed.
- Recommended fix: log the exception type, not the URL or a connection string.
- Without CICIDS2017: yes.

## Research limits that are implemented on purpose

These are not defects. They have to stay visible when a result is written up.

- The score is the alert flow. Re-query changes `FINALIZE` versus `NEEDS_REVIEW` for borderline calibrated confidence. It does not change the probability. A tie across conditions on the predicted label is a valid outcome. `docs/decisions/0002-single-flow-score.md`.
- Low confidence does not retrieve. Unlabeled neighbors are not treated as confirmation. `app/agents/reasoning/policy.py`.
- The operational re-query actions are `same_source_ip` and `same_destination_ip` only. Conversation and time are available to the oracle. `AGENTS.md`.
- Source-IP splitting keeps a host on one side of the fit and often hides destination neighbors that fell in another split. `app/data/preprocessing/split.py`.
- Destination port remains a feature and can stand in for a service used by a particular attack script. The limitation is stored on the model.
- The oracle is an evidence-completeness bound. It does not read labels and it is not an accuracy bound. `docs/decisions/0008-oracle-without-labels.md`.
- The default explanation cites the largest logistic contributions. A negative fidelity gap on that explanation checks the perturbation code. It is not an evaluation of a language model. `docs/decisions/0005-fidelity-gap.md`.
- `llm_cost` is null. Token counts are stored only when a provider returns them. `app/evaluation/investigation.py`.

## Prioritized remaining work

Do not start these until they are approved.

1. Run the four conditions on CICIDS2017 `GeneratedLabelledFlows`, on the test split, and archive dataset hash, model version, seed, thresholds, and the stored limitations with the metrics. This is the only step that can answer the research question. It needs the dataset.
2. Add a synthetic oracle test, including the time-window relationship, before quoting oracle numbers. No dataset required.
3. Replace `create_all` / `drop_all` with incremental migrations before the schema changes again, and compare columns in the migration test. No dataset required.
4. Run the migration and the test suite once on PostgreSQL before calling that engine verified. No dataset required.
5. Split the language-model prompt so the verdict sits outside `<untrusted_evidence>`. No dataset required. Needed only if that provider will be used in a reported run.
6. Measure full-export ingest and training time, and decide whether those stay on the CLI. Needs the dataset.
7. Add the brief-versus-implementation note on `docs/project_context.md`, and log the health-check exception type. No dataset required.

Items 2 through 5 and 7 can be done on the synthetic fixture. Item 1 is the research run. Item 6 is an operational measurement of that same run.
