# VERITY

VERITY is a research backend for security-alert investigation. A security operations center receives alerts that may be malicious, benign, or too thin to call. A conventional classifier scores the features it already has. VERITY adds a bounded lookup of related network flows and records whether that lookup changes the investigation outcome.

The research question is: can bounded, uncertainty-driven evidence retrieval improve cybersecurity alert investigation, and do the benefits justify the extra complexity, latency, and cost?

This repository answers that with a runnable comparison, not with a precomputed claim. It does not include a frontend.

## Architecture

```text
alert
  -> validate and normalize
  -> optional initial evidence (the flow itself)
  -> logistic-regression score on that flow
  -> calibrated confidence, kept separate from the raw score
  -> stopping policy
  -> at most two targeted retrievals, or one oracle neighborhood
  -> verdict (BENIGN, MALICIOUS, or NEEDS_REVIEW)
  -> read-only explanation
```

The classifier does not see retrieved flows and does not see the ground-truth label. Retrieval can change whether a borderline case is finalized or sent to review. It does not rewrite the score. Details and the four experimental conditions are in [docs/architecture.md](docs/architecture.md) and [AGENTS.md](AGENTS.md).

## Technology

- Python 3.11+ (tested on 3.12)
- FastAPI, Pydantic v2, Uvicorn
- SQLAlchemy 2 and Alembic
- SQLite locally, PostgreSQL when `VERITY_DATABASE_URL` points at it
- pandas, NumPy, scikit-learn, joblib
- pytest, Ruff

XGBoost is not used. Logistic regression is the baseline because its coefficients support the fidelity check and no comparison has yet shown that a tree model is required.

## Repository layout

```text
app/        API, investigation, data, model, evaluation
tests/      unit, integration, API, and fidelity tests
scripts/    inspect, train, evaluate, run experiments
docs/       architecture, API, dataset, methodology, decisions
alembic/    schema migration
artifacts/  local frames and model files (not committed)
data/       local CSV drop folder (not committed)
```

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

## Environment

Settings use the `VERITY_` prefix. See `.env.example`.

| Variable | Role |
| --- | --- |
| `VERITY_DATABASE_URL` | Default `sqlite:///./artifacts/verity.db` |
| `VERITY_ARTIFACT_DIR` | Frames and joblib models |
| `VERITY_DATA_DIR` | CSV files the API is allowed to read |
| `VERITY_MAX_REQUERY_ROUNDS` | 0, 1, or 2. The controller will not go above 2 |
| `VERITY_FINALIZE_CONFIDENCE` | Default 0.85 |
| `VERITY_REVIEW_CONFIDENCE` | Default 0.55 |
| `VERITY_LLM_PROVIDER` | `template` (default) or `openai_compatible` |
| `VERITY_LLM_API_KEY` | Only for the HTTP provider. Leave empty for local use |

Do not commit `.env`.

## Database

SQLite is created on startup when `VERITY_AUTO_CREATE_TABLES` is true. For a migration-managed database, including PostgreSQL:

```bash
alembic upgrade head
```

The URL comes from `VERITY_DATABASE_URL`. Flow CSVs and model binaries are files, not rows.

## Running the backend

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
```

- Health: `GET /api/v1/health`
- Interactive docs: `GET /docs`

The process binds to localhost. There is no authentication. Treat it as a local research service.

## Tests

```bash
pytest
ruff check app tests scripts alembic
ruff format --check app tests scripts alembic
```

Tests build a small CSV with CICFlowMeter-style columns. They do not download CICIDS2017 and they do not call a language-model API.

## Dataset setup

The first dataset is CICIDS2017 (Sharafaldin, Lashkari, and Ghorbani, ICISSP 2018), from the Canadian Institute for Cybersecurity. It is not bundled.

1. Download `GeneratedLabelledFlows.zip` if you want relational retrieval. Those CSVs include Flow ID, Source IP, Destination IP, ports, protocol, timestamp, flow statistics, and Label.
2. `MachineLearningCSV.zip` can train the baseline but has no IP columns, so retrieval stays off and the split is marked as not session-aware.
3. Unpack the CSVs under `data/`, for example `data/cicids2017/`.

```bash
python scripts/inspect_dataset.py --csv data/cicids2017
```

See [docs/dataset.md](docs/dataset.md) for labels, leakage, and timestamp limits. LANL is a later dataset and is not required.

## Training the baseline

```bash
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017
python scripts/evaluate_baseline.py --model-id <model-id> --split test
```

Or `POST /api/v1/models/train` after `POST /api/v1/datasets/{dataset_id}/ingest`. Training is synchronous. On the full CICIDS2017 export it is a long request. The response metrics are from that fit, not from a paper.

## Running an investigation

```bash
curl -s -X POST http://127.0.0.1:8741/api/v1/alerts \
  -H 'Content-Type: application/json' \
  -d '{"dataset_id":"cicids2017","evidence_id":"<evidence-id>"}'

curl -s -X POST http://127.0.0.1:8741/api/v1/investigations \
  -H 'Content-Type: application/json' \
  -d '{"alert_id":"<alert-id>","model_id":"<model-id>","condition":"investigation_bounded_requery"}'
```

The alert response does not include the label. The investigation response includes the verdict, the raw scores, the calibrated confidence when it exists, evidence references, the history, and a read-only explanation. If explanation generation fails, the verdict is still stored.

## Running experiments

```bash
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test
```

Omit `--condition` to run all four conditions. `--limit` records a partial run in the experiment config so it is not mistaken for a full-split result. `GET /api/v1/metrics` returns metric definitions and the stored numbers for an experiment id.

## Current limitations

- No authentication, no frontend, and no distributed workers.
- The full CICIDS2017 files are not in the repository. Published numbers have to be produced by a run.
- The model is a single-flow logistic regression. Retrieval does not change its score.
- Re-query is aimed at borderline calibrated confidence. Low confidence goes to review without a lookup, because neighbor flows are not treated as class confirmation.
- Source-IP splitting reduces host leakage and also hides many destination-IP neighbors that landed in another split.
- CICIDS2017 timestamps are coarse capture-clock values. Parsed times are not claimed to be UTC.
- The default explanation is a template over logistic contributions, not a language model.
- The oracle condition is an upper bound on how much related flow context can be fetched without reading labels. It is not an upper bound on accuracy.
- Token counts are stored when a provider returns them. Dollar cost is not invented.
- `llm_cost` is null until a price table is an explicit, sourced input.
