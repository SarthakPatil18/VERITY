# HTTP API

Base path: `/api/v1`. Interactive schema: `/docs`.

Errors use one shape:

```json
{"error": {"code": "not_found", "message": "..."}}
```

Validation errors add `details` and omit the raw request body. Dataset failures can add `report`.

## Health

`GET /api/v1/health`

`status` is `ok` or `degraded`. The database field is `ok` or `unavailable`. A failed database check returns HTTP 503.

## Datasets

`GET /api/v1/datasets?limit=&offset=`

`POST /api/v1/datasets/{dataset_id}/ingest`

```json
{"relative_path": "cicids2017", "name": "CICIDS2017", "source": "...", "version": null, "seed": 42}
```

`dataset_id` is 1–64 characters: letters, numbers, underscore, hyphen. The server uses that id. Ingest is synchronous and returns the dataset when preparation finishes. `relative_path` is resolved inside `VERITY_DATA_DIR`. Absolute paths and `..` are rejected.

`GET /api/v1/datasets/{dataset_id}/status` returns the same record, including class counts, split strategy, warnings, and limitations. There is no background ingest job.

## Models

`GET /api/v1/models?limit=&offset=`

`POST /api/v1/models/train`

```json
{"dataset_id": "cicids2017", "name": "logistic_baseline", "seed": 42, "calibration": "sigmoid"}
```

`calibration` is `sigmoid` (Platt) or `isotonic`. The response includes holdout metrics from the test split. Those metrics were not used to choose hyperparameters; the hyperparameters are fixed.

`POST /api/v1/models/evaluate`

```json
{"model_id": "...", "split": "test"}
```

`split` may be `train`, `validation`, or `test`. A train evaluation includes a warning. This call rescores the stored frame; it does not return a hardcoded report.

## Alerts

`POST /api/v1/alerts`

Dataset mode:

```json
{"dataset_id": "cicids2017", "evidence_id": "<id from the prepared frame>"}
```

Feature mode, for an alert that is not in a dataset:

```json
{"features": {"flow_duration": 1200, "total_fwd_packets": 4}}
```

Sending both, or sending a ground-truth key such as `label`, is HTTP 422. `GET /api/v1/alerts/{alert_id}` returns features and identity only.

## Investigations

`POST /api/v1/investigations`

```json
{
  "alert_id": "...",
  "model_id": "...",
  "condition": "investigation_bounded_requery",
  "generate_explanation": true
}
```

`condition` is one of `ml_baseline`, `investigation_no_requery`, `investigation_bounded_requery`, `oracle_retrieval`.

`GET /api/v1/investigations/{investigation_id}` returns the stored record: verdict, predicted label, raw scores, calibrated confidence, evidence, retrieval actions, history, timings, model and dataset versions, and explanation or `explanation_error`.

## Experiments

`POST /api/v1/experiments`

```json
{
  "name": "test-split",
  "dataset_id": "cicids2017",
  "model_id": "...",
  "condition": "investigation_bounded_requery",
  "seed": 42,
  "split": "test",
  "limit": null,
  "generate_explanation": true,
  "faithfulness_sample_size": 20
}
```

`split` is `test` or `validation`. Training rows are rejected as an experiment split by not being offered. `limit` keeps the run reproducible but the stored limitations say it was not the full split.

`GET /api/v1/experiments` lists runs. `GET /api/v1/experiments/{experiment_id}` returns config, metrics, limitations, and investigation ids.

## Metrics

`GET /api/v1/metrics` returns definitions and the latest experiment, if one exists.

`GET /api/v1/metrics?experiment_id=` returns that run's stored metrics. Definitions are text. Numeric fields come from the run.

## Status codes

| Code | When |
| --- | --- |
| 201 | Dataset, model, alert, investigation, or experiment created |
| 200 | Read or evaluate |
| 400 | Dataset content or path rejected |
| 403 | Cross-site state-changing request |
| 404 | Unknown id |
| 409 | Dataset id already used, or model artifact missing |
| 422 | Request body failed validation |
| 500 | Unexpected error, message sanitized |
| 503 | Health check cannot reach the database |
