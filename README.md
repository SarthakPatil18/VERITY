# VERITY

**Verified, Evidence-based Reasoning & Investigation Triage, Yielding Explanations**

Research backend for security-alert investigation. VERITY asks whether a bounded, uncertainty-driven lookup of related network flows can improve an investigation, and whether that benefit justifies the extra latency and complexity.

The service compares four conditions on the same model and the same split. It records the metrics of each run. It does not ship a precomputed result, and it does not include a frontend. The page index is [docs/README.md](docs/README.md).

## Investigation path

```text
alert
  → validate
  → alert flow as initial evidence
  → logistic regression on that flow
  → calibrated confidence, stored separately from the raw score
  → stopping policy
  → at most two targeted retrievals, or one oracle neighborhood
  → verdict: BENIGN, MALICIOUS, or NEEDS_REVIEW
  → read-only explanation
```

The classifier scores the alert flow only. Retrieved flows can move a borderline case between a recorded label and `NEEDS_REVIEW`. They do not change the score. A low calibrated confidence is referred without a further lookup. Ground-truth labels stay out of the model and out of the re-query policy. The evidence rules are in [docs/evidence_sufficiency.md](docs/evidence_sufficiency.md).

## Conditions

| Condition | API value | Behavior |
| --- | --- | --- |
| Conventional baseline | `ml_baseline` | Classifier label. No retrieval |
| Investigation, no re-query | `investigation_no_requery` | Alert flow plus the stopping policy |
| Bounded re-query | `investigation_bounded_requery` | At most two additional retrieval rounds |
| Oracle retrieval | `oracle_retrieval` | One neighborhood fetch, then the same policy |

The oracle is an upper bound on related-flow context. It is not an upper bound on accuracy. Details are in [docs/architecture.md](docs/architecture.md) and [docs/research_methodology.md](docs/research_methodology.md).

## Stack

Python 3.11+ (developed on 3.12), FastAPI, Pydantic v2, Uvicorn, SQLAlchemy 2, Alembic, pandas, NumPy, scikit-learn, and joblib. SQLite is the local database and the one the tests use. PostgreSQL 16.16 was checked for schema migrations, constraints, and one synthetic ingest, investigation, and experiment; `pytest` remains on SQLite. pytest, Ruff, and mypy are the checks.

Logistic regression is the baseline. Its coefficients support the fidelity check.

## Layout

```text
app/        API, investigation workflow, data, model, evaluation
tests/      unit, integration, API, and fidelity tests
scripts/    inspect, train, evaluate, run experiments
docs/       architecture, API, schema, training, investigation, operations
alembic/    schema migration
artifacts/  local frames and model files (not committed)
data/       local CSV folder (not committed)
```

Engineering rules for further work are in [AGENTS.md](AGENTS.md). The documentation map is [docs/README.md](docs/README.md). [docs/project_context.md](docs/project_context.md) is the original brief, not a description of this code.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Settings use the `VERITY_` prefix. `.env` stays local. The full list is in [docs/operations.md](docs/operations.md).

| Variable | Purpose |
| --- | --- |
| `VERITY_DATABASE_URL` | Default `sqlite:///./artifacts/verity.db` |
| `VERITY_ARTIFACT_DIR` | Frames and model files |
| `VERITY_DATA_DIR` | CSV directory the API may read |
| `VERITY_MAX_REQUERY_ROUNDS` | `0`, `1`, or `2`. The controller never exceeds 2 |
| `VERITY_FINALIZE_CONFIDENCE` | Default `0.85` |
| `VERITY_REVIEW_CONFIDENCE` | Default `0.55` |
| `VERITY_LLM_PROVIDER` | `template` (default) or `openai_compatible` |
| `VERITY_LLM_API_KEY` | HTTP provider only. Empty for local use |
| `VERITY_LLM_MAX_RETRIES` | `0` to `2`. Default `1`. See `docs/explanation.md` |

SQLite is created on startup when `VERITY_AUTO_CREATE_TABLES` is true. For a migration-managed database:

```bash
alembic upgrade head
```

Flow tables and model binaries are files under `VERITY_ARTIFACT_DIR`, not database rows. Liveness is `GET /api/v1/health/live`. Readiness is `GET /api/v1/health/ready`. Local Compose for the API and PostgreSQL is in [docs/deployment.md](docs/deployment.md). PostgreSQL 16.16 accepted the schema migrations and constraints in a separate check, while `pytest` and the Docker Compose stack have not been run against PostgreSQL.

## Run

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
```

- Liveness: `GET /api/v1/health/live`
- Readiness: `GET /api/v1/health/ready`
- Health: `GET /api/v1/health`
- API reference: `GET /docs`
- Contract notes: [docs/api.md](docs/api.md)

The process binds to localhost and is intended for local research. It does not authenticate callers.

## Tests

```bash
bash scripts/ci.sh
```

That installs the `dev` extra with pip, then runs pytest, the API and integration tests, `ruff check`, `ruff format --check`, mypy, an Alembic upgrade and downgrade on a new SQLite file, and a process startup against `/api/v1/health/live`, `/health/ready`, and `/health`. The same steps are in [docs/ci.md](docs/ci.md) and `.github/workflows/ci.yml`. They do not download CICIDS2017 and they do not need an API key. A GitHub-hosted run of that workflow has not been observed from this environment.

The individual commands are:

```bash
pytest
ruff check app tests scripts alembic
ruff format --check app tests scripts alembic
mypy app
```

## Dataset

The first dataset is CICIDS2017 (Sharafaldin, Lashkari, and Ghorbani, ICISSP 2018), published by the Canadian Institute for Cybersecurity. The files are not in this repository.

1. Use `GeneratedLabelledFlows` when retrieval is required. Those CSVs include Flow ID, source and destination addresses, ports, protocol, timestamp, flow statistics, and Label.
2. `MachineLearningCSV` can train the baseline. It has no IP columns, so retrieval stays off and the split is marked as not session-aware.
3. Unpack the CSVs under `data/`, for example `data/cicids2017/`.

```bash
python scripts/validate_cicids2017.py --csv data/cicids2017
python scripts/inspect_dataset.py --csv data/cicids2017
```

Labels, leakage controls, duplicate headers, corrupt rows, and timestamp limits are in [docs/dataset.md](docs/dataset.md). The small CSV used by the tests is not a CICIDS2017 result. LANL is a later dataset and is not required for this backend.

## Train

```bash
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017
python scripts/evaluate_baseline.py --model-id <model-id> --split test
```

`POST /api/v1/datasets/{dataset_id}/ingest` and `POST /api/v1/models/train` do the same work over HTTP. Training is synchronous. On the full export it is a long request. The numbers in the response come from that fit.

Calibration is Platt scaling on the validation split (`sigmoid`). Isotonic regression is available. Raw classifier scores and calibrated confidence are separate fields.

## Investigate

```bash
curl -s -X POST http://127.0.0.1:8741/api/v1/alerts \
  -H 'Content-Type: application/json' \
  -d '{"dataset_id":"cicids2017","evidence_id":"<evidence-id>"}'

curl -s -X POST http://127.0.0.1:8741/api/v1/investigations \
  -H 'Content-Type: application/json' \
  -d '{"alert_id":"<alert-id>","model_id":"<model-id>","condition":"investigation_bounded_requery"}'
```

The alert payload carries features and identity. The investigation record carries the verdict, raw scores, calibrated confidence when it exists, evidence references, history, and a read-only explanation. A failed explanation leaves the verdict stored.

## Experiments

```bash
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test
```

Omit `--condition` to run all four conditions on the same seeded cohort. `--limit` is recorded so a partial run is not quoted as a full-split result. The stored configuration includes the dataset and split, the three seeds, the model version, the calibration method, the artifact hash, and the retrieval caps and temporal window. A second run with that same configuration is refused unless `--allow-repeat` is set, and that flag stores a new row instead of changing the first. Export a row without changing it:

```bash
python scripts/export_experiment.py --experiment-id <experiment-id> --output baseline.json
python scripts/compare_experiments.py --baseline baseline.json --candidate bounded.json
```

`compare_experiments.py` pairs cases by `evidence_id` on a shared `cohort_sha256` and reports exact McNemar tests and seeded paired bootstrap confidence intervals (with a source-IP dependence limitation). `GET /api/v1/metrics` returns the metric definitions (including `false_negative_rate`, `roc_auc_calibrated`, `pr_auc_calibrated`, `p95_latency_ms`, and `explanation_latency_ms`) and the stored numbers. The protocol is in [docs/research/experimental-protocol.md](docs/research/experimental-protocol.md).

## Scope

- Local research service: no authentication, no frontend, no job queue.
- CICIDS2017 is supplied by the operator. Metrics are produced by a run.
- One flow is scored. Re-query applies to borderline calibrated confidence. Low confidence is `NEEDS_REVIEW`.
- Splits are grouped by source IP when that column exists. Destination neighbors in another split are not retrieved.
- Timestamps are capture-clock values from the CSV.
- The default explanation is a template over logistic contributions. An OpenAI-compatible provider is optional.
- Token counts are stored when a provider returns them. `llm_cost` stays null until a price table is supplied as an input.
- Significant design choices are in [docs/decisions](docs/decisions/).
