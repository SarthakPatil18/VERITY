# VERITY engineering source of truth

VERITY (Verified, Evidence-based Reasoning & Investigation Triage, Yielding Explanations) is a research backend. It asks whether a bounded, uncertainty-driven evidence lookup can improve investigation of cybersecurity alerts, and whether that benefit justifies the extra latency and complexity.

This file is the engineering contract for the implemented backend. The original project brief is preserved in `docs/project_context.md`. If code and this document disagree, change one of them in the same commit and record why.

## What this project is not

- It does not claim to have invented multi-agent investigation or evidence enrichment.
- It does not ship fabricated accuracy, latency, or fidelity numbers. Metrics are computed from a run and stored with that run.
- It does not include a frontend.
- It is a modular monolith. Do not add Redis, Celery, Kafka, Kubernetes, a vector database, or a distributed agent framework without a recorded reason.
- It is for local research. It does not authenticate callers and is not a production SOC control.

## Scope of this repository

This repository contains the FastAPI backend (`app/`) and the React/Vite dashboard (`frontend/`) that calls `/api/v1` (with a local sample fallback when offline). The original brief in `docs/project_context.md` is not the implementation spec.

## Research conditions

The backend can run four conditions. Names in the API:

| Condition | API value | What it does |
| --- | --- | --- |
| A. Conventional ML baseline | `ml_baseline` | Scores the alert flow and emits BENIGN or MALICIOUS. No retrieval |
| B. Investigation without re-query | `investigation_no_requery` | Initial evidence plus the stopping policy, with re-query disabled |
| C. Bounded re-query | `investigation_bounded_requery` | Same policy, at most two additional retrieval rounds |
| D. Oracle retrieval | `oracle_retrieval` | One neighborhood retrieval of every implemented relationship, then the same policy with re-query disabled |

The classifier scores only the alert flow. Extra flows do not change that score. They can change `FINALIZE` versus `NEEDS_REVIEW` when calibrated confidence is borderline and a required context gap can be filled. A run that shows no accuracy gain is a valid result. Do not "fix" it by feeding labels or neighbor features into the model without a new, leakage-reviewed design.

## Stopping policy

Three facts stay independent: the classifier band, the evidence-sufficiency status of each required gap, and the investigation outcome. The exact status rules are in [docs/evidence_sufficiency.md](docs/evidence_sufficiency.md).

Bands, using `finalize_confidence` (default 0.85) and `review_confidence` (default 0.55):

- `high`: calibrated P(predicted class) ≥ 0.85. Outcome `FINALIZE`. No re-query.
- `borderline`: 0.55 ≤ calibrated confidence < 0.85. Outcome depends on sufficiency.
- `low`: calibrated confidence < 0.55. Outcome `NEEDS_REVIEW`. No re-query. The alert flow may already have been collected, because the band is known only after prediction.
- `uncalibrated`: no calibrator, or no calibrated confidence. Investigation conditions return `NEEDS_REVIEW` with reason `uncalibrated_score`. The baseline condition still reports the classifier's own label and sets `is_calibrated` to false. An uncalibrated score is never treated as a probability.

A value of exactly 0.55 is borderline, not low.

For a borderline case the controller may request `same_source_ip` and then `same_destination_ip`, in that order, and only when that gap is `open` (the endpoint exists and the store reports unseen candidates). A gap is not resolved by a missing IP, an empty result, a duplicate id, or a record that does not share the requested endpoint. Those cases become `NEEDS_REVIEW` with reasons `missing_endpoint`, `no_new_evidence`, or `contradictory_evidence`. A store that has the endpoint and no candidates is `unavailable` and can finalize as `borderline_context_resolved`.

The controller is the only component that increments the re-query count. The hard cap is 2, even if a caller passes a larger number, and it is checked again before each round. `same_conversation` and `temporal_neighborhood` are implemented for the oracle and for direct store tests. They are not separate re-query steps: conversation is the intersection of the two IP relationships, and the public timestamps are too coarse to treat a time window as an independent evidence source.

Every retrieval history event records why the retrieval ran. Accepted evidence keeps its source file, source row, action, and relationship. Duplicate ids and records that fail the relationship check are listed on that event and are not added to the evidence used for the verdict. The explanation runs after the verdict is saved and cannot change the verdict, the raw scores, or the calibrated confidence.

## Evidence

Retrieval uses CICFlowMeter fields that exist on the flow export: source IP, destination IP, ports, protocol, and timestamp. It does not invent endpoint, user, or host logs.

- Initial evidence is the alert flow.
- `same_source_ip` returns other flows from that source IP.
- `same_destination_ip` returns other flows to that destination IP.
- `same_conversation` returns other flows with both IPs.
- `temporal_neighborhood` returns flows that share an endpoint and fall inside the configured capture-clock window (default 300 seconds).

Each record keeps an evidence id, source file, source row, timestamp when it parsed, retrieval round, action, reason, and relationship. Duplicate ids are suppressed. Each action is capped (`max_evidence_per_action`, oracle cap separate). Empty results are empty, not errors. A missing alert flow is a retrieval failure.

Labels are stored on the internal flow row and in the `ground_truth` table. `EvidenceRecord` forbids extra fields, and the retriever does not expose `label_for`. Experiments join labels only after the controller returns.

When a split is in force, retrieval sees only that split. Grouping by source IP keeps a host's flows together, so source context usually survives. Destination context often does not, because other hosts are in other splits. That under-retrieval is intentional leakage control and must be reported as a limitation.

The MachineLearningCSV distribution has no IP columns. Ingestion still trains a baseline, records `stratified_row_no_session_key`, and disables relational retrieval. Do not report that split as session-aware.

## Model

The baseline is class-weighted logistic regression on numeric flow features. Identifiers (flow id, source IP, destination IP, source port, timestamp) and the label are not features, and training refuses a feature list that contains them. Destination port and protocol are features; destination port can proxy for services used by particular CICIDS2017 attacks, and that limitation is stored on the model.

Feature order is the known CICFlowMeter list, then any other allowed name in the order the caller passed it. Constant columns are dropped using the training split only. Median imputation and scaling are inside the saved sklearn pipeline and are fit on training rows only. The scaler records how many rows it saw, and that count is checked against the training split. Platt scaling (`sigmoid`, the default) or isotonic regression is fit on validation decision scores, with the same seed, and the calibrator records how many validation rows it saw. Isotonic regression is refused below 20 validation rows or 5 rows of each class. That floor is a guard against a step function fit on a handful of rows. It is not a claim that isotonic calibration is better or worse than Platt scaling. Test rows are scored after the model is frozen. There is no hyperparameter search. Class imbalance is handled with `class_weight="balanced"`, not by resampling, and the training class counts are stored.

`raw_scores` are the base estimator's `predict_proba`. `calibrated_confidence` is set only when a calibrator exists and is the calibrated probability of the predicted class. A non-finite alert feature is treated as missing and imputed. An unknown key on the alert is ignored. A missing required feature is an error.

Evaluation reports accuracy, macro precision, macro recall, macro F1, per-class precision, recall, F1, and support, the confusion matrix, the false-positive rate, the false-negative rate, ROC-AUC, PR-AUC, both Brier scores, reliability bins, expected calibration error, and investigation/retrieval/explanation latencies including P95. Paired condition comparison (`app/evaluation/comparison.py`, `scripts/compare_experiments.py`) computes exact McNemar tests and seeded paired bootstrap confidence intervals on a shared `cohort_sha256`, noting source-IP dependence. Those numbers describe the split that was scored. A synthetic fixture is not a CICIDS2017 result.

A saved model is a joblib file. Loading it checks the schema version, the feature list, the feature order, the calibrator type, that the calibrator is fit, that its method matches the metadata, and, when the caller has the stored digest, the file hash. A missing, unreadable, or mismatched artifact raises `model_not_ready` with an actionable message.

## Explanation and fidelity

Explanation runs only after `save_verdict` commits. A provider failure records `explanation_error` and leaves the verdict. The explanation schema has no verdict field. If a provider returns one, it is discarded and noted.

The default provider is `template`. It is deterministic and is not a language model. It cites the largest absolute logistic contributions. Set `VERITY_LLM_PROVIDER=openai_compatible` plus base URL, API key, and model name to use an OpenAI-compatible HTTP API. The key is an environment variable, is sent only as a header, and is redacted from log lines. Timeouts and HTTP 429, 500, 502, 503, and 504 are retried at most twice (`VERITY_LLM_MAX_RETRIES`, 0 to 2). Other HTTP errors and invalid JSON are not retried. Provider errors name the failure type and do not include the key or the response body. See `docs/explanation.md`.

The finished case (verdict, scores, contributions, allowed feature names) stays outside `<untrusted_evidence>`. Only retrieved field values go inside that block, after control characters and a forged closing delimiter are removed. The system instruction says not to follow instructions found there. Unknown feature names and unknown evidence ids are removed from the structured explanation. After generation, the controller restores the saved verdict fields and the evidence list.

Fidelity Gap, defined in `app/evaluation/faithfulness.py` and ADR 0005:

`FG = CFI - IFI`

IFI is the mean absolute change in calibrated P(MALICIOUS) when each cited feature is replaced, one at a time, by its training-set median. CFI is the same mean for an equal-sized control set: non-cited features with the smallest absolute logistic coefficients. `FG < 0` means the cited features move the prediction more than the controls. The gap is undefined without a calibrator, without a cited model feature, without a remaining control, or without a training median. A one-feature addition (setting a trained feature to a supplied value) is a separate diagnostic and is unsupported for a name the model was not trained on. Naming a column, or a template that cites the largest coefficients, is not a measured claim of faithfulness.

## Persistence

PostgreSQL is the intended shared database. SQLite is the local default (`VERITY_DATABASE_URL`). ORM tables hold dataset metadata, model metadata, alerts, ground truth, investigations, and experiments. Flow frames are CSV files with a SHA-256 in `metadata.json`. The loader refuses a pickle frame. Models are joblib files under `VERITY_ARTIFACT_DIR`, checked against the stored digest before load. Joblib still executes a matching file, so the artifact directory is not an upload target. Do not put the CSV or the model binary in a table. Artifact, log, and SQLite files are created owner-only.

`alembic upgrade head` applies revisions `0001_initial` through `0002_experiment_fingerprint`, which create the six tables explicitly and add the unique experiment fingerprint index. `alembic downgrade base` drops those tables in foreign-key order and leaves unrelated tables alone. Local startup also calls `create_all` when `VERITY_AUTO_CREATE_TABLES` is true. Change a table and add a new revision together. SQLite remains the default and the database the test suite uses. PostgreSQL 16.16 was later checked for this schema, for constraint and rollback behavior, and for one synthetic ingest, investigation, and experiment. That check is not a production load test, and the Docker image was not built. Dataset ids are `String(64)` so a configured id fits a length-enforcing database.

## API

Routes live under `/api/v1`. Handlers validate and delegate. Business logic stays in services. The investigation policy stays in `app/agents` and `app/services/investigation_controller.py`.

State-changing requests that send `Sec-Fetch-Site` with a value other than `same-origin` or `none` are rejected. Requests that omit the header are allowed. Do not compare `Origin` with `Host`.

Dataset paths supplied to the API must stay inside `VERITY_DATA_DIR`. A CSV symlink that resolves outside that directory is rejected. Scripts that an operator runs locally may open a CSV path the operator passed. There is no multipart upload and no authentication. Errors use `{"error": {"code", "message"}}`. List responses omit experiment case logs. Ground-truth labels are joined only on the stored experiment case log, after the controller returns. See `docs/api.md`.

## Conventions

- Python 3.11+ (developed on 3.12). Type public functions. Pydantic v2 models are the contracts at process boundaries.
- Ruff is the formatter and linter (`ruff check`, `ruff format`).
- Tests use synthetic CICIDS-shaped CSVs. Do not require the full dataset or a live LLM key.
- Do not log API keys, and do not put ground-truth fields on alert or evidence payloads.
- Prefer a new explicit limitation string over a silent behavior change.
- Do not add a dependency for a problem the standard library or the current stack already solves.

## Module map

| Path | Responsibility |
| --- | --- |
| `app/main.py` | Application factory |
| `app/api/` | HTTP, middleware, error shape |
| `app/core/` | Settings, logging, errors, path checks |
| `app/schemas/` | Pydantic contracts |
| `app/data/` | CICIDS2017 load, clean, split |
| `app/data/evidence_store/` | Flow indexes and relationship queries |
| `app/models/` | Baseline training, calibration, prediction, artifacts |
| `app/agents/retrieval/` | Retrieval adapter with no label access |
| `app/agents/pattern_matching/` | Classifier call on the alert flow |
| `app/agents/reasoning/` | Sufficiency and stopping policy |
| `app/agents/requery/` | Choice of the next permitted action |
| `app/agents/explanation/` | Read-only explanation checks |
| `app/services/investigation_controller.py` | State machine and re-query cap |
| `app/evaluation/` | Metrics, fidelity gap, and paired statistical comparison |
| `app/storage/` | ORM, sessions, repositories |
| `app/integrations/llm/` | Template and OpenAI-compatible providers |
| `scripts/` | Validate, inspect, train, evaluate, run/export/compare experiments |
| `tests/` | Unit, integration, API, and evaluation tests |

## Commands

From the repository root, with the virtualenv active:

```bash
alembic upgrade head
pytest
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
bash scripts/ci.sh
```

`bash scripts/ci.sh` is the continuous-integration sequence: a pip install of the `dev` extra, pytest, the API and integration tests, Ruff lint and format, mypy, a clean-database Alembic upgrade and downgrade, and a startup health check. See `docs/ci.md`. It does not need CICIDS2017 or an API key.

Research logs are one JSON line per event, written by this process. They include investigation and experiment ids and durations. They do not include secrets or retrieved flow text. `NEEDS_REVIEW` is an expected outcome, not an application error. See `docs/operations.md`.

See `README.md` for dataset placement and the research scripts.
