# HTTP API

Base path: `/api/v1`. Interactive schema: `/docs`.

Errors use one shape:

```json
{"error": {"code": "not_found", "message": "..."}}
```

Validation errors add `details` and omit the raw request body. Dataset failures can add `report`. Unknown routes use the same shape. An unexpected failure returns `internal_error` and does not include a traceback. A database failure on a route other than health returns HTTP 503 and `database_unavailable`. The response never includes a connection string.

There is no authentication. Bind the process to localhost. There is no multipart upload. A state-changing request whose body exceeds `VERITY_MAX_REQUEST_BYTES` (default 2 MB) returns HTTP 413. That includes a declared `Content-Length` and a chunked body that omits the header. List endpoints take `limit` from 1 to 100 and `offset` from 0 to 100000.

## Health

`GET /api/v1/health/live` returns `status: ok` and the version. It does not open the database.

`GET /api/v1/health/ready` and `GET /api/v1/health` run `SELECT 1`. `status` is `ok` or `degraded`. The database field is `ok` or `unavailable`. A failed database check returns HTTP 503.

## Datasets

`GET /api/v1/datasets?limit=&offset=`

`POST /api/v1/datasets/{dataset_id}/ingest`

```json
{"relative_path": "cicids2017", "name": "CICIDS2017", "source": "...", "version": null, "seed": 42}
```

`dataset_id` is 1–64 characters: letters, numbers, underscore, hyphen. The server uses that id. Ingest is synchronous and returns the dataset when preparation finishes. `relative_path` is a `.csv` file or a directory of CSV files inside `VERITY_DATA_DIR`. Absolute paths, `..`, and a CSV symlink that resolves outside that directory are rejected. The files must fit in `VERITY_MAX_DATASET_BYTES`.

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

There is no separate prediction route. Evaluation, investigation, and experiment creation are the calls that load a model. An unknown `model_id` is HTTP 404 `not_found`. Evaluate accepts any string, so an empty id is also HTTP 404. An investigation or experiment `model_id` that is empty or longer than 64 characters is HTTP 422 `invalid_request`. A model row whose file is missing, unreadable, hashed differently from the stored digest, built for an unsupported schema, lists an identifier or label as a feature, disagrees with the saved feature order, or whose calibrator is missing, unfitted, or a different method from the metadata is HTTP 409 `model_not_ready`. The message does not include a filesystem path or a traceback. The model row stays in the registry. No investigation row and no experiment row are inserted.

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

Sending both, or sending a ground-truth key such as `label`, is HTTP 422. A feature map can hold at most 256 names. `GET /api/v1/alerts/{alert_id}` returns features and identity only. It does not return a ground-truth label.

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

`GET /api/v1/investigations/{investigation_id}` returns the stored record: verdict, predicted label, raw scores, calibrated confidence, evidence, retrieval actions, history, timings, model and dataset versions, and explanation or `explanation_error`. Evidence text is data. It is not executed. The record does not include a ground-truth label. The explanation cannot replace the verdict.

`InvestigationController` catches `RetrievalFailed` and `ExplanationError`. Neither becomes HTTP 502 on this route. A retrieval failure is HTTP 201. `verdict` is `NEEDS_REVIEW`, `decision_reason` is `retrieval_failure`, and `error_code` is `retrieval_failure`. An explanation failure is also HTTP 201. The verdict is unchanged and `explanation_error` is set. The model artifact is loaded before that controller runs. A failure at load time is the HTTP 409 described under Models, and it does not create an investigation.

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

`GET /api/v1/experiments` lists runs. The list omits the per-case log (`cases_omitted` and `case_count` replace it). `GET /api/v1/experiments/{experiment_id}` returns config, metrics, limitations, investigation ids, and the case log. That log is where ground-truth labels are joined, after the investigation has finished. Labels are not on the alert or investigation responses.

`POST /api/v1/experiments/compare` runs a paired statistical comparison (`app/evaluation/comparison.py`) between two stored experiment runs (`baseline_experiment_id`, `candidate_experiment_id`, optional `n_bootstrap` and `seed`) that share the same `cohort_sha256`, dataset, model, artifact hash, and calibration method. It returns exact McNemar p-values and seeded paired bootstrap confidence intervals for strict accuracy, needs-review rate, and mean latency.

## Metrics

`GET /api/v1/metrics` returns definitions and the latest experiment, if one exists.

`GET /api/v1/metrics?experiment_id=` returns that run's stored metrics. Definitions are text. Numeric fields come from the run.

## Status codes

| Code | When |
| --- | --- |
| 201 | Dataset, model, alert, investigation, or experiment created |
| 200 | Read or evaluate |
| 400 | Dataset content or path rejected (`dataset_invalid`), calibration rejected (`calibration_failed`), or the model and dataset do not match (`error`) |
| 403 | Cross-site state-changing request. The body code is `cross_site_rejected` |
| 404 | Unknown id or unknown route (`not_found`) |
| 405 | The method is not implemented for that path. `DELETE /api/v1/health` returns `method_not_allowed` |
| 409 | Dataset id already used (`conflict`), or evaluate, investigation, or experiment cannot load the artifact (`model_not_ready`) |
| 413 | Request body larger than `VERITY_MAX_REQUEST_BYTES` (`request_too_large`) |
| 422 | Request body failed validation (`invalid_request`, `invalid_alert`, or `prediction_input`) |
| 500 | Unexpected failure (`internal_error`, message generic), an illegal investigation transition (`invalid_investigation_state`), or an experiment that stops (`experiment_failed`) |
| 502 | `retrieval_failed` or `explanation_failed` only if that exception reaches the error handler. Investigation and experiment execution catch both. A retrieval failure is HTTP 201 with `NEEDS_REVIEW`. An explanation failure is HTTP 201 with `explanation_error` |
| 503 | A route other than health cannot use the database (`database_unavailable`). Health returns this status with `status` `degraded` and `database` `unavailable` |

## Example requests

The process in these examples is `http://127.0.0.1:8741`. Replace the ids with values returned by the previous call. A CICIDS path works only after those CSVs are on disk. These bodies do not contain a result.

```bash
curl -s http://127.0.0.1:8741/api/v1/health/live
curl -s http://127.0.0.1:8741/api/v1/health/ready

curl -s -X POST http://127.0.0.1:8741/api/v1/datasets/cicids2017/ingest \
  -H 'Content-Type: application/json' \
  -d '{"relative_path":"cicids2017","name":"CICIDS2017","seed":42}'

curl -s -X POST http://127.0.0.1:8741/api/v1/models/train \
  -H 'Content-Type: application/json' \
  -d '{"dataset_id":"cicids2017","name":"logistic_baseline","seed":42,"calibration":"sigmoid"}'

curl -s -X POST http://127.0.0.1:8741/api/v1/models/evaluate \
  -H 'Content-Type: application/json' \
  -d '{"model_id":"<model-id>","split":"test"}'

curl -s -X POST http://127.0.0.1:8741/api/v1/alerts \
  -H 'Content-Type: application/json' \
  -d '{"dataset_id":"cicids2017","evidence_id":"<evidence-id>"}'

curl -s -X POST http://127.0.0.1:8741/api/v1/investigations \
  -H 'Content-Type: application/json' \
  -d '{"alert_id":"<alert-id>","model_id":"<model-id>","condition":"investigation_bounded_requery","generate_explanation":true}'

curl -s -X POST http://127.0.0.1:8741/api/v1/experiments \
  -H 'Content-Type: application/json' \
  -d '{"name":"test-split","dataset_id":"cicids2017","model_id":"<model-id>","condition":"ml_baseline","seed":42,"split":"test"}'

curl -s http://127.0.0.1:8741/api/v1/metrics
```
