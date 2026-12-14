<div align="center">

# VERITY

**Verified, Evidence-based Reasoning & Investigation Triage, Yielding Explanations**

*A modular FastAPI research backend for evaluating whether bounded, uncertainty-driven evidence lookup improves cybersecurity alert investigation.*

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0%2B-D71F00?style=flat-square)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.5%2B-F7931E?style=flat-square&logo=scikit-learn&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-140%20passed%20(SQLite)-1f8a65?style=flat-square)
![Checks](https://img.shields.io/badge/ruff%20%26%20mypy-passing-1f8a65?style=flat-square)

[Summary](#executive-summary) • [Architecture](#system-architecture) • [Pipeline](#core-pipeline--key-capabilities) • [Reference](#domain-reference-tables) • [Structure](#repository-structure) • [Getting Started](#getting-started--verification) • [API](#api-endpoints-reference)

</div>

---

## Executive Summary

Security Operations Centers receive high volumes of network alerts where a single flow record often lacks the surrounding context needed to distinguish benign activity from an attack.

- **Static scoring misses context:** Conventional classifiers score an isolated alert row and emit a label without checking whether supporting context is missing.
- **Unbounded enrichment adds cost and noise:** Fetching every possible neighbor for every alert increases latency and risks leaking split boundaries or ground-truth labels.
- **Opaque explanations:** Post-hoc narratives can hallucinate feature importance or alter the recorded decision if not strictly isolated.

**VERITY** addresses this with a deterministic, modular-monolith research backend that compares four experimental conditions on the same frozen model and seeded cohort. The classifier scores only the alert flow; calibrated confidence (`sigmoid` or `isotonic`) drives a bounded stopping policy (at most two targeted retrieval rounds: `same_source_ip` then `same_destination_ip`) to decide between `BENIGN`, `MALICIOUS`, and `NEEDS_REVIEW`. Ground-truth labels are joined only after the controller returns, and read-only explanations are generated after the verdict commits and evaluated via Fidelity Gap (`FG = CFI - IFI`).

---

## System Architecture

VERITY runs as a single FastAPI process backed by SQLAlchemy/Alembic (SQLite by default; PostgreSQL 16.16 schema-checked) and local CSV/joblib artifacts under `VERITY_ARTIFACT_DIR`. There is no frontend, no caller authentication, and no distributed job queue.

```text
+-----------------------------------------------------------------------------+
|                              FastAPI (/api/v1)                              |
|         Sec-Fetch-Site check · Request size guard · Error envelope          |
+--------------------------------------+--------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                    InvestigationController (State Machine)                  |
|                                                                             |
|  Alert --> [1. Initial Flow] --> [2. PatternMatcher: Logistic Regression]   |
|                  |                        |                                 |
|                  v                        v                                 |
|          EvidenceStore            Calibrated P(class)                       |
|       (split-confined,                    |                                 |
|        no label access)                   v                                 |
|                  ^               [3. Stopping Policy]                       |
|                  |                 |-- High (>= 0.85) ---> FINALIZE         |
|                  |                 |-- Low  (<  0.55) ---> NEEDS_REVIEW     |
|                  +-- Re-query -----+-- Borderline [0.55, 0.85)              |
|                     (max 2 rounds:        |                                 |
|                      same_source_ip ->    v                                 |
|                      same_destination_ip) [4. Verdict Commit (SQLite/PG)]   |
|                                           |                                 |
|                                           v                                 |
|                                  [5. Read-Only Explainer]                   |
|                                   (template | openai_compatible)            |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                     Experiment & Evaluation Framework                       |
|  4 Conditions · Ground-Truth Join · Fidelity Gap (FG = CFI - IFI) · Export  |
|  Metrics: Accuracy, Macro-F1, FPR, FNR, ROC-AUC, PR-AUC, ECE, P95 Latency   |
|  Paired Comparison: Exact McNemar Test & Seeded Paired Bootstrap CIs        |
+-----------------------------------------------------------------------------+
```

---

## Core Pipeline & Key Capabilities

### 1. Dataset Ingestion & Leakage Control
- Loads CICFlowMeter CSVs (`GeneratedLabelledFlows` with IP/port/protocol/timestamp fields for retrieval, or `MachineLearningCSV` for baseline-only runs without IP columns).
- Normalizes column names, drops duplicate columns (such as `Fwd Header Length.1`), normalizes labels (`BENIGN` / `MALICIOUS`), and rejects pickle files or CSV symlinks escaping `VERITY_DATA_DIR`.
- Splits into `train`, `validation`, and `test` grouped by `source_ip` when available (`source_ip_group`), confining retrieval strictly to the alert's split.

### 2. Baseline Model & Calibration
- Trains a `class_weight="balanced"` logistic regression pipeline (median imputation and scaling fit on training rows only; constant columns dropped using the training split).
- Excludes identifier columns (`flow_id`, `source_ip`, `destination_ip`, `source_port`, `timestamp`) and labels from features.
- Fits Platt scaling (`sigmoid`, default) or isotonic regression (refused below 20 validation rows or 5 rows per class) on validation decision scores, storing `raw_scores` and `calibrated_confidence` separately.

### 3. Stopping Policy & Bounded Re-Query
- Enforces a hard cap of `2` re-query rounds centrally inside `InvestigationController`.
- Borderline cases (`0.55 <= calibrated_confidence < 0.85`) query `same_source_ip` and then `same_destination_ip` only when that gap is `open`.
- Missing endpoints, empty results, duplicate IDs, or non-matching records resolve to `NEEDS_REVIEW` with explicit reasons (`missing_endpoint`, `no_new_evidence`, `contradictory_evidence`, `uncalibrated_score`).

### 4. Read-Only Explanation & Fidelity Gap
- Runs only after `save_verdict` commits; provider errors set `explanation_error` without altering the verdict.
- Default `template` provider cites the largest absolute logistic contributions; optional `openai_compatible` HTTP provider isolates retrieved fields inside `<untrusted_evidence>` and strips unknown feature names or evidence IDs.
- Computes **Fidelity Gap** (`FG = CFI - IFI`) by comparing mean absolute calibrated probability shifts when cited features (`IFI`) vs. smallest-coefficient control features (`CFI`) are replaced by training medians.

### 5. Four-Condition Experiment & Statistical Comparison
- Evaluates `ml_baseline`, `investigation_no_requery`, `investigation_bounded_requery`, and `oracle_retrieval` over the exact same seeded cohort (`cohort_sha256`).
- Refuses duplicate experiment fingerprints unless `--allow-repeat` is supplied, and records `--limit` when running partial smoke cohorts.
- Computes classification (`accuracy`, `macro_f1`, `false_positive_rate`, `false_negative_rate`), ranking/calibration (`roc_auc_calibrated`, `pr_auc_calibrated`, `brier_score_calibrated`, `expected_calibration_error`), and efficiency (`mean_latency_ms`, `median_latency_ms`, `p95_latency_ms`, `retrieval_latency_ms`, `explanation_latency_ms`).
- Supports paired condition comparison via [scripts/compare_experiments.py](scripts/compare_experiments.py) (exact McNemar test and seeded paired bootstrap CIs, with an explicit source-IP dependence limitation).

---

## Domain Reference Tables

### Research Conditions

| Condition | API Value | Behavior |
| --- | --- | --- |
| A. Conventional baseline | `ml_baseline` | Classifier label on the alert flow. No retrieval. |
| B. Investigation without re-query | `investigation_no_requery` | Initial alert flow plus stopping policy. Re-query disabled. |
| C. Bounded re-query | `investigation_bounded_requery` | Initial flow plus at most 2 targeted retrieval rounds. |
| D. Oracle retrieval | `oracle_retrieval` | One neighborhood fetch of all implemented relationships, then stopping policy. |

### Confidence Bands & Stopping Policy

| Band | Calibrated Confidence | Outcome | Re-Query |
| --- | --- | --- | --- |
| `high` | `>= 0.85` (`VERITY_FINALIZE_CONFIDENCE`) | `FINALIZE` | None |
| `borderline` | `0.55 <= p < 0.85` | `FINALIZE` or `NEEDS_REVIEW` (by sufficiency) | Up to 2 rounds (`same_source_ip` -> `same_destination_ip`) |
| `low` | `< 0.55` (`VERITY_REVIEW_CONFIDENCE`) | `NEEDS_REVIEW` | None |
| `uncalibrated` | No calibrator | `NEEDS_REVIEW` (`uncalibrated_score`) | None |

### Environment Variables (`VERITY_`)

| Variable | Purpose |
| --- | --- |
| `VERITY_DATABASE_URL` | Default `sqlite:///./artifacts/verity.db` |
| `VERITY_ARTIFACT_DIR` | Prepared flow frames and joblib model artifacts |
| `VERITY_DATA_DIR` | CSV directory the API is permitted to read (`./data`) |
| `VERITY_MAX_REQUERY_ROUNDS` | `0`, `1`, or `2` (controller enforces hard cap of `2`) |
| `VERITY_FINALIZE_CONFIDENCE` | Default `0.85` |
| `VERITY_REVIEW_CONFIDENCE` | Default `0.55` |
| `VERITY_LLM_PROVIDER` | `template` (default) or `openai_compatible` |
| `VERITY_LLM_API_KEY` | HTTP provider API key (redacted from logs; empty for local use) |
| `VERITY_LLM_MAX_RETRIES` | `0` to `2` (default `1`) |

---

## Repository Structure

> Note: VERITY is a backend-only research service; no frontend UI exists in this repository.

```text
verity/
├── alembic/                    # Schema migrations (0001_initial, 0002_experiment_fingerprint)
├── app/
│   ├── main.py                 # FastAPI application factory
│   ├── api/                    # /api/v1 routers, middleware, error handlers
│   ├── core/                   # Settings, structured JSON logging, path checks, constants
│   ├── schemas/                # Pydantic v2 contracts
│   ├── data/                   # CICIDS2017 loaders, validation, preprocessing, evidence_store
│   ├── models/                 # Baseline trainer, calibrators, predictor, joblib artifacts
│   ├── agents/                 # retrieval, pattern_matching, reasoning, requery, explanation
│   ├── services/               # InvestigationController, ExperimentService, dataset/model services
│   ├── evaluation/             # classification, calibration, investigation, faithfulness, comparison
│   ├── storage/                # SQLAlchemy ORM models, sessions, repositories
│   └── integrations/llm/       # template and openai_compatible explanation providers
├── docs/                       # Architecture, API, database, dataset, protocol, decisions, reports
├── requirements/               # Hashed build and runtime requirement files
├── scripts/                    # validate_cicids2017, inspect, train, evaluate, run/export/compare, ci.sh
├── tests/                      # Unit, integration, API, and evaluation tests (synthetic fixtures)
├── Dockerfile                  # Non-root python:3.12-slim-bookworm container definition
└── docker-compose.yml          # Local API + PostgreSQL 16 service definition
```

---

## Getting Started & Verification

### Prerequisites & Setup

Python 3.11+ (developed on 3.12; verified on 3.14).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
```

### Run the API Server

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
```

OpenAPI documentation is served at `http://127.0.0.1:8741/docs`.

### Dataset, Training, Investigation & Experiments

Unpack CICIDS2017 CSVs (`GeneratedLabelledFlows` for retrieval, or `MachineLearningCSV` for baseline-only) under `data/cicids2017/`:

```bash
# 1. Validate and inspect dataset
python3 scripts/validate_cicids2017.py --csv data/cicids2017
python3 scripts/inspect_dataset.py --csv data/cicids2017

# 2. Train and evaluate baseline
python3 scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017
python3 scripts/evaluate_baseline.py --model-id <model-id> --split test

# 3. Run all four conditions on the same seeded cohort, export, and compare
python3 scripts/run_experiments.py --dataset-id cicids2017 --model-id <model-id> --split test
python3 scripts/export_experiment.py --experiment-id <experiment-id> --output baseline.json
python3 scripts/compare_experiments.py --baseline baseline.json --candidate bounded.json
```

### Verification Commands

```bash
bash scripts/ci.sh
```

Individual checks:

```bash
pytest
ruff check app tests scripts alembic
ruff format --check app tests scripts alembic
mypy app
```

---

## API Endpoints Reference

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health/live` | None | Liveness probe (`status`, `version`) |
| `GET` | `/api/v1/health/ready` | None | Readiness probe (verifies database connectivity) |
| `GET` | `/api/v1/health` | None | Combined service and database health status |
| `GET` | `/api/v1/datasets` | None | List registered datasets |
| `POST` | `/api/v1/datasets/{dataset_id}/ingest` | None | Validate, split, and register a CSV dataset inside `VERITY_DATA_DIR` |
| `GET` | `/api/v1/datasets/{dataset_id}/status` | None | Get dataset registration status and split metadata |
| `GET` | `/api/v1/models` | None | List trained baseline models |
| `POST` | `/api/v1/models/train` | None | Train and calibrate a baseline model synchronously |
| `POST` | `/api/v1/models/evaluate` | None | Evaluate a saved model on a dataset split |
| `POST` | `/api/v1/alerts` | None | Register an alert payload for investigation |
| `GET` | `/api/v1/alerts/{alert_id}` | None | Retrieve a stored alert (without ground-truth labels) |
| `POST` | `/api/v1/investigations` | None | Run an investigation under a selected research condition |
| `GET` | `/api/v1/investigations/{investigation_id}` | None | Retrieve investigation verdict, evidence, history, and explanation |
| `GET` | `/api/v1/experiments` | None | List stored experiment runs (omits per-case logs) |
| `POST` | `/api/v1/experiments` | None | Execute an experiment condition on a seeded cohort |
| `GET` | `/api/v1/experiments/{experiment_id}` | None | Retrieve full experiment metrics and case logs |
| `GET` | `/api/v1/metrics` | None | Return metric definitions and stored summary metrics |

### Security & Limitations

- **Local research scope:** No caller authentication; state-changing requests sending a cross-site `Sec-Fetch-Site` header (other than `same-origin` or `none`) are rejected (`403`).
- **Database verification:** SQLite is the local default and what `pytest` runs against. PostgreSQL 16.16 was checked for schema migrations, constraints, and one synthetic ingest/investigation/experiment; `pytest` and the Docker Compose stack have not been run against PostgreSQL.
- **CICIDS2017 data:** No CICIDS2017 CSVs or precomputed benchmark metrics are shipped in this repository. Synthetic test fixtures verify pipeline contracts only.
- **Model artifacts:** Loaded via `joblib` after verifying schema, feature order, and SHA-256 digest; `VERITY_ARTIFACT_DIR` is not an untrusted upload target.
- **Statistical & feature caveats:** `destination_port` and `protocol` are model features and can proxy for service-specific attacks; paired McNemar/bootstrap comparisons treat alerts as exchangeable despite shared `source_ip` grouping; `llm_cost` stays `null` unless a price table is supplied.
