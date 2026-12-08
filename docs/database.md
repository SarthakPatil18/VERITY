# Database schema

Revision `0001_initial` creates six tables. Flow frames and model binaries are files under `VERITY_ARTIFACT_DIR`, not rows.

SQLite is the database the tests and local setup use. PostgreSQL is the intended shared database. On 8 December 2026, 9:19 pm IST, PostgreSQL 16.16 and `psycopg` 3.3.10 ran `0001_initial`, enforced the primary and foreign keys, and stored one synthetic investigation and one experiment through the API. The pytest suite still uses SQLite. The columns use `String`, `JSON`, and `DateTime(timezone=True)`. On PostgreSQL 16 those are `varchar`, `json`, and `timestamp with time zone`. Dataset ids are `varchar(64)`. Model, alert, and investigation ids are `varchar(36)`.

```mermaid
erDiagram
  datasets ||--o{ models : trains
  datasets ||--o{ alerts : sources
  alerts ||--o| ground_truth : labels
  alerts ||--o{ investigations : starts
  models ||--o{ investigations : scores
  datasets ||--o{ investigations : context
  datasets ||--o{ experiments : measured
  models ||--o{ experiments : measured
```

`investigations.model_id` and `investigations.dataset_id` are nullable. A feature-only alert has no dataset. An investigation still requires an alert row.

## datasets

`id`, `name`, `version`, `source`, `status`, `content_hash`, `split_strategy`, `artifact_path`, `metadata_json`, `created_at`, `updated_at`.

`metadata_json` holds class counts, the split description, warnings, limitations, and file hashes. It does not hold the flow table.

## models

`id`, `name`, `version`, `dataset_id`, `algorithm`, `calibration_method`, `artifact_path`, `artifact_sha256`, `metadata_json`, `metrics_json`, `created_at`.

`dataset_id` references `datasets.id`. `metrics_json` is the score of the frozen model on the test split of that fit. It is not a selected hyperparameter result. There is no search.

## alerts

`id`, `dataset_id`, `evidence_id`, `features_json`, `identity_json`, `created_at`.

`dataset_id` is null when the client sent a feature map. `identity_json` holds the IPs, ports, protocol, and timestamp the client supplied. It does not hold a label.

## ground_truth

`alert_id` references `alerts.id` and is the primary key. `label_binary` is `BENIGN` or `MALICIOUS`. `label_original` is the CSV string.

Investigation and re-query code do not read this table. `ExperimentService` reads it after the controller returns.

## investigations

Identity and status: `id`, `alert_id`, `status`, `condition`, `model_id`, `model_name`, `model_version`, `dataset_id`, `dataset_version`.

Verdict fields, written by `save_verdict` and not by the explanation step: `verdict`, `predicted_label`, `raw_scores_json`, `calibrated_confidence`, `calibrated_probabilities_json`, `is_calibrated`, `decision_reason`.

Provenance: `evidence_json`, `evidence_ids_json`, `retrieval_actions_json`, `history_json`, `requery_rounds`, `retrieval_operations`, `retrieval_failures`, `error_code`, `error_message`.

Timing: `started_at`, `ended_at`, `duration_ms`, `investigation_duration_ms`.

Explanation, written after the verdict: `explanation_json`, `explanation_provider`, `explanation_error`.

`history_json` is the state list. Each event has `state`, `at`, and `detail`. Retrieval details include why the retrieval ran, which ids were accepted, which were duplicates, and which were contradictory.

## experiments

`id`, `name`, `status`, `condition`, `dataset_id`, `model_id`, `dataset_version`, `model_version`, `seed`, `run_fingerprint`, `config_json`, `metrics_json`, `limitations_json`, `investigation_ids_json`, `error_message`, `started_at`, `ended_at`.

`run_fingerprint` is a unique nullable column. A repeated configuration stores the fingerprint and a second insert is a conflict. `allow_repeat` leaves the column empty. A failed run clears it so another attempt can insert. `config_json` also holds the fingerprint, the cohort ids, the seeds, and the condition claim. `metrics_json` holds the aggregate metrics and the case log. The case log is where `ground_truth_label` appears, with `ground_truth_joined_after_investigation` set. `GET /api/v1/experiments` omits that case log. `GET /api/v1/experiments/{id}` returns it.

A second run with the same fingerprint does not update the row. `allow_repeat` inserts another row.

## Commands

```bash
alembic upgrade head
alembic downgrade base
```

Downgrade drops these six tables in foreign-key order. It does not drop unrelated tables. Local startup also calls `create_all` when `VERITY_AUTO_CREATE_TABLES` is true. `create_all` does not alter an existing table. After a schema change, use a new Alembic revision or a new database file.
