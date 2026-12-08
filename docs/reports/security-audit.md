# VERITY security audit

Reviewed: 8 December 2026, 4:01 pm IST.

Scope: the backend in this tree, including uncommitted reliability and calibration changes. This pass read `AGENTS.md` and the application modules named below. It did not change application code, did not run an exploit, and did not add a test.

This service does not authenticate callers. That is the engineering contract in `AGENTS.md` and the OpenAPI description in `app/main.py`. It is recorded under accepted design, not as a defect discovered in this review.

Uploaded CSVs and retrieved flow fields are untrusted data. Nothing in the investigation path executes text found in those fields. Explanations run after the verdict is stored and cannot replace it.

## Severity

| Level | Meaning in this review |
| --- | --- |
| Critical | Remote code execution or disclosure of a secret, without local filesystem access |
| High | A reachable control failure that changes a verdict, leaks labels into the model, or bypasses the re-query cap |
| Medium | Code execution or process exhaustion that requires write access to a configured directory, or a missing check on a file this process later loads |
| Low | A residual limit that does not cross the explanation or verdict boundary |
| Informational | Reviewed, and the control holds, or the behavior is an accepted design |

No Critical or High finding is recorded. Four residual findings are below. The other review areas are controls that hold.

## Findings

### Medium — dataset frames are unpickled without a digest

`DatasetService.register_prepared` writes `artifacts/datasets/<id>/flows.pkl` with `DataFrame.to_pickle`. `DatasetCache.load` checks that the path stays under `VERITY_ARTIFACT_DIR`, then calls `pandas.read_pickle`. It does not hash the pickle before loading it. The dataset `content_hash` is the hash of the prepared CSV content, and it is used as a cache key, not as a check on the pickle bytes.

`joblib.load` in `app/models/artifacts/store.py` also executes the artifact. That path checks `expected_sha256` when the caller passes the digest stored on the model row, and it logs only the exception type if loading fails. Replacing the joblib file without updating that digest fails the load. Replacing both the file and the stored digest would still execute, because a matching hash does not make the format safe.

There is no HTTP upload of a pickle or a joblib file. The API writes both during ingest and training. A caller who can only send JSON cannot supply this payload. A local writer who can replace `flows.pkl` can run code as the VERITY user the next time that dataset is loaded.

Relevant code: `app/services/dataset_service.py`, `app/services/dataset_cache.py`, `app/models/artifacts/store.py`.

### Medium — CSV ingest is bounded by file size, then loaded in-process

`assert_total_size` sums `stat().st_size` and rejects a total above `VERITY_MAX_DATASET_BYTES` (default 2_000_000_000). The read happens after that check. There is no row cap, and `Settings` does not reject an unbounded `max_dataset_bytes` the way it rejects `max_request_bytes` outside 1 to 50_000_000. Ingest and training run on the request thread and parse the whole frame with pandas.

A file that grows after the `stat` check can exceed the cap that was just enforced. The API does not accept the CSV bytes in the body. The caller names a relative path that must already exist inside `VERITY_DATA_DIR`. The default bind is `127.0.0.1`. This is a local availability limit, not a remote upload.

Relevant code: `app/core/security.py` (`assert_total_size`), `app/core/config.py`, `app/data/loaders/cicids2017.py`, `app/services/dataset_service.py`.

### Low — artifact, database, and log files use the process umask

`mkdir`, `to_pickle`, `write_text`, `joblib.dump`, and `FileHandler` do not set a restrictive mode. With a typical umask of `022`, those files are readable by other users on the same machine. They are not world-writable. The Docker image creates user `verity` (uid 10001) and `chown`s `/app`, which is stronger than the local process. Compose publishes the API on `127.0.0.1:8741` and does not publish the database port.

Log lines go through `RedactingFormatter`. Startup logs `settings.public_dict()`, which omits the API key and the database URL. Flow contents and investigation rows can still be read from the artifact directory or the SQLite file by another local user.

Relevant code: `app/main.py`, `app/core/logging.py`, `Dockerfile`, `docker-compose.yml`.

### Low — a missing Content-Length is not capped before the body is parsed

`RequestSizeMiddleware` rejects `POST`, `PUT`, and `PATCH` when `Content-Length` is present and larger than `VERITY_MAX_REQUEST_BYTES` (default 2_000_000, validator ceiling 50_000_000). A missing or chunked length is passed through. The middleware comment says that case is bounded by schema limits. Those limits apply after the body is read. Alert feature maps are then capped at 256 names of at most 128 characters. Dataset ingest bodies are a path, not the CSV.

The default listener is localhost. This is an availability gap for a client that can reach the port and omits `Content-Length`.

Relevant code: `app/api/middleware.py`, `app/schemas/alert.py`.

### Low — the evidence delimiter strip is an exact string

`sanitize_untrusted_text` drops characters below 0x20 except newline and tab, truncates the value, and replaces the exact substring `</untrusted_evidence>`. A different case or extra space is left in place. `build_user_payload` puts only sanitized evidence id, relationship, source file, timestamp, source IP, and destination IP inside the block. Numeric flow features and labels are not copied into the prompt. The system instruction says not to follow instructions in that block.

The explanation schema has no verdict field. `OpenAICompatibleProvider` drops `verdict`, `predicted_label`, `calibrated_confidence`, and `raw_scores` if a model returns them. `ExplanationGenerator` drops feature names that are not in the trained list and evidence ids that were not retrieved. After generation, `restore_verdict` writes the saved verdict fields back. A provider failure stores `explanation_error` and leaves the verdict. The default provider is `template`, which does not call a network model.

A successful prompt injection can change explanation prose when an operator sets `VERITY_LLM_PROVIDER=openai_compatible`. It does not change the stored verdict, the raw scores, or the calibrated confidence.

Relevant code: `app/core/security.py`, `app/integrations/llm/schemas.py`, `app/integrations/llm/base.py`, `app/integrations/llm/openai_compatible.py`, `app/agents/explanation/generator.py`, `app/services/verdict_service.py`.

### Low — Compose ships a known database password

`docker-compose.yml` sets `POSTGRES_USER` and `POSTGRES_PASSWORD` to `verity`. The database service has no published host port. The file comment says to change the password before sharing the machine. The API connection URL is an environment variable. `public_dict` logs `sqlite` or `external`, not the URL. This is a local default, not an application login.

## Review by area

### 1. CSV upload validation

There is no multipart upload. `POST /api/v1/datasets` takes `relative_path`. `resolve_under_root` requires a relative path with no `..` and no NUL, then `Path.resolve` must stay inside `VERITY_DATA_DIR`. `dataset_id` must match `[A-Za-z0-9_-]{1,64}`.

`discover_csv_files` keeps only files whose resolved path stays inside the dataset directory and whose suffix is `.csv`. A symlink that resolves outside is rejected. Headers must be UTF-8 and non-empty. Duplicate column names are renamed and dropped. A row whose field count does not match the header is skipped and counted, not repaired. Empty files and header-only files raise `DatasetValidationError`.

`scripts/inspect_dataset.py` opens the path the operator passed. `AGENTS.md` allows that for a local script. The HTTP API does not.

Tests: `test_path_traversal_is_rejected`, `test_csv_symlink_outside_the_directory_is_rejected`, `test_non_csv_and_duplicate_dataset_are_rejected`, `test_empty_and_header_only_csvs_are_rejected`, `test_faulty_csv_is_normalized_without_leaking_identifiers`.

### 2. File size limits

See the Medium finding. The byte cap is enforced once, before `read_csv`. Request JSON has a separate declared-length cap.

### 3. Path traversal protection

API dataset paths cannot be absolute and cannot contain `..`. Resolution follows symlinks and then requires the result to stay under the data root. Model and frame loads use `assert_under_root` against `VERITY_ARTIFACT_DIR`. Error text uses the file name (`path.name`), not the full path.

### 4. File storage permissions

See the Low finding. No explicit `0o600` or `0o700`.

### 5. Environment variable handling

Settings use prefix `VERITY_` and optional `.env`. `.gitignore` ignores `.env` and `.env.*` except `.env.example`. Unknown variables are ignored. `max_requery_rounds` cannot exceed 2. `llm_max_retries` cannot exceed 2. Confidence thresholds must sit strictly between 0 and 1, with review below finalize. `get_settings` is cached for the process. `.env.example` contains no live key.

`max_dataset_bytes` is the setting without an upper validator. That is part of the size finding.

### 6. Secret exposure

`llm_api_key` is optional and is not in `public_dict`. The OpenAI-compatible client sends it only as an `Authorization` header. Provider errors do not include the key or the response body. Database URLs are not written by the health or database error handlers. Those handlers log the exception type.

The redaction filter covers `sk-` tokens, `ghp_` tokens, `github_pat_` tokens, `api_key=` assignments, bearer tokens, and userinfo in URLs. It is not a general secret scanner. A secret that matches none of those patterns can still be logged if a future message includes it.

Tests: `test_secret_redaction_and_untrusted_text`, `test_log_formatter_redacts_a_traceback`, `test_database_and_unexpected_failures_hide_secrets`, `test_health_database_failure_does_not_return_the_url`, `test_provider_timeout_invalid_json_and_http_error_are_safe`, `test_missing_key_and_provider_configuration`.

### 7. Logging sensitive information

Startup logs the public settings dict. Unhandled errors, database errors, health failures, artifact load failures, and interrupted-investigation failures log the exception type, not the message. The unexpected-error investigation row stores a fixed sentence, not the exception text. Tests pass a message containing `secret-token` and assert it is absent from the response and the stored row.

### 8. SQL injection

Queries go through SQLAlchemy `select`, `Session.get`, and column assignments. The only `text()` in the application is `SELECT 1` in the health check, with no request input. No query is built by concatenating a request field. This review found no SQL injection.

### 9. Unsafe deserialization

See the Medium pickle finding. `metadata.json` is `json.loads`, which does not execute code. CSV parsing does not execute cell text.

### 10. Model artifact loading

Order in `load_artifact`: path under the artifact root, file exists, SHA-256 matches the stored digest when one is supplied, then `joblib.load`, then schema version, feature list, blocked identifier and label names, pipeline feature order, calibrator type, fitted state, and method match. Failures raise `model_not_ready` (HTTP 409) before an investigation or experiment row is inserted. Messages do not include the filesystem path. The schema-version message echoes the version value stored in the file.

The hash check rejects a swapped file. It does not make `joblib` a safe format. See the Medium finding.

Tests: `test_artifact_hash_and_feature_list_are_checked`, `test_model_artifact_failures_are_http_errors_without_a_verdict`.

### 11. API request validation

Handlers use Pydantic models. Alert creation accepts either a dataset evidence id or a feature map, not both, and rejects ground-truth keys. Feature maps are capped. Investigation and experiment ids are length-limited. The condition is an enum of the four research conditions. Validation errors omit the raw `input` field. Extra investigation state is not part of the create body.

### 12. Resource exhaustion

See the size finding and the Content-Length finding. Evidence actions are capped (`max_evidence_per_action` default 50, oracle cap default 200). Explanation prompt evidence is capped at 20 records. Provider retries are at most two, and only for timeout and HTTP 429, 500, 502, 503, and 504. There is no request rate limit. That matches the unauthenticated local design. It is not a separate defect.

### 13. Malicious evidence content

Retrieved records become `EvidenceRecord` (`extra="forbid"`). Features are floats or null. Strings on the record are identifiers, addresses, timestamps, and reasons produced by the store, not shell commands. The retriever does not call `label_for`. No investigation module evaluates evidence text as code. Duplicate ids and records that fail the relationship check are listed on the history event and are not added to the evidence used for the verdict.

### 14. Prompt injection through retrieved data

See the Low delimiter finding. The verdict boundary holds in code and in `test_explanation_cannot_replace_score_or_verdict`, `test_evidence_cannot_close_the_untrusted_block`, `test_prompt_wraps_evidence_as_untrusted_data`, and `test_provider_accepts_json_and_discards_a_verdict`.

### 15. LLM provider security

The default provider is `template`. It does not open a network connection. The optional client posts only to `VERITY_LLM_BASE_URL`, which is operator configuration, not a request field. The key is a header. Timeouts are required to be positive. Response bodies are not logged. Invalid JSON and schema mismatches become `ExplanationError` without the body. This review found no request-controlled SSRF.

### 16. Cross-site request protections

`FetchSiteMiddleware` rejects `POST`, `PUT`, `PATCH`, and `DELETE` when `Sec-Fetch-Site` is present and is not `same-origin` or `none`. The response code is `cross_site_rejected` (HTTP 403). A missing header is allowed, which is required for non-browser clients. The app does not compare `Origin` with `Host`. CORS is off unless `VERITY_CORS_ORIGINS` is set, and `allow_credentials` is false. There are no cookies. A browser page on another origin cannot use ambient authority this service does not have.

Test: `test_cross_site_post_is_rejected_and_get_is_not`.

### 17. Error response information leakage

`VerityError` returns its `code` and `message`. Unexpected exceptions return `internal_error` and "An unexpected error occurred." `OperationalError` returns `database_unavailable` and logs the type. Validation details drop `input`. HTTP exception text is truncated to 300 characters. Dataset errors name the file, not the directory. Model load errors do not include the artifact path. Health failure returns `degraded` and does not include the database URL.

Caller-supplied ids (dataset id, model id, evidence id) appear in not-found and conflict messages. That restates the id the caller sent.

### 18. Ground-truth label exposure

Labels stay on the internal `FlowRow` and in the `ground_truth` table. `EvidenceRecord` and `AlertContext` forbid extra fields and have no label field. Alert creation rejects forbidden feature keys. Investigation modules do not call `label_for`. `public_record` copies features, addresses, and provenance, not `label_binary` or `label_original`.

`GET /experiments` omits the case log. `GET /experiments/{id}` includes `ground_truth_label` with `ground_truth_joined_after_investigation: true`. That join happens in `ExperimentService` after `InvestigationController.run` returns. It is the evaluation record, not model input. The list endpoint is the one that hides it.

Tests: `test_investigation_modules_do_not_read_labels`, `test_evidence_record_rejects_label_fields`, `test_store_returns_real_relationships_without_labels`, `test_real_store_two_rounds_do_not_expose_labels`, `test_oracle_neighborhood_keeps_provenance_and_no_labels`, `test_list_metrics_drop_case_logs`.

### 19. Investigation state manipulation

The create request does not accept a status, a history, or a verdict. The controller owns transitions. `_transition` raises `InvestigationStateError` for an edge that is not in the table, and that event is not appended. An unexpected exception after `start` records `investigation_interrupted` with a fixed message and still returns HTTP 500. The client cannot mark an investigation completed.

Test: `test_invalid_transition_is_refused_and_not_recorded`.

### 20. Re-query budget bypass

`ABSOLUTE_MAX_REQUERY_ROUNDS` is 2. Settings rejects a larger environment value. The create API does not take a budget. The controller sets `max_rounds` to `min(request.max_requery_rounds, 2)` only for `investigation_bounded_requery`. Before each round it stops when `rounds >= max_rounds` or `rounds >= 2`. A loop counter also stops at `2 + 3`. `investigation_no_requery` and `oracle_retrieval` pass `requery_enabled=False`. `select_request` only returns `same_source_ip` and then `same_destination_ip`, and only for an open gap with a positive candidate count. The classifier is not given neighbor features.

Test: `test_budget_is_capped_at_two_even_if_the_caller_asks_for_more`.

## Accepted design

- No authentication and no authorization. Any local caller can ingest, train, investigate, and read an experiment case log, including labels on that log. `test_openapi_describes_the_unauthenticated_api` locks the description.
- Bind default `127.0.0.1`. Compose publishes the same port on localhost. The container process listens on `0.0.0.0` inside the network namespace.
- Explanations are read-only. Fidelity Gap is a measurement, not a claim that a template citation is faithful.
- Synthetic fixtures are pipeline checks. This audit does not treat them as CICIDS2017 results.
- PostgreSQL 16.16 was exercised earlier for schema and one synthetic API flow. The pytest suite still uses SQLite. That is not a security control gap in the queries reviewed here.

## Not claimed

This review did not fuzz the CSV parser, did not attempt to load a malicious pickle, and did not call a live language-model endpoint. Findings are limited to behavior visible in the current source and the tests named above.

## Remediation

Applied after the review above. The findings stay as the record of what was inspected. There were no Critical or High findings. The Medium and Low findings were fixed as follows. Model joblib loading was not replaced: scikit-learn persistence uses joblib, the digest check was already present, and a matching file still executes. That residual is unchanged.

| Finding | Change | Regression test |
| --- | --- | --- |
| Medium — dataset frames unpickled | Frames are `flows.csv`. `read_frame` checks `frame_sha256` before parsing and refuses a `.pkl` name or a pickle protocol header. `pandas.read_pickle` is not on this path | `test_frame_is_csv_and_a_pickle_name_is_refused` |
| Medium — CSV size | `VERITY_MAX_DATASET_BYTES` cannot exceed 2_000_000_000. `VERITY_MAX_DATASET_ROWS` cannot exceed 5_000_000. The loader counts bytes read, so a `stat` that under-reports the size still hits the cap. Parsing stops at the row cap | `test_csv_byte_cap_does_not_trust_stat`, `test_csv_row_cap_stops_a_short_row_file`, `test_dataset_limits_cannot_exceed_the_ceiling` |
| Low — file mode | Directories this process creates are mode `0700`. Frame, model, log, and SQLite files are mode `0600`. The process umask is `077` | `test_artifact_log_and_database_are_owner_only` |
| Low — missing Content-Length | `RequestSizeMiddleware` counts the body. A chunked body over the cap returns HTTP 413 and is not passed to the application. A small body without the header still proceeds | `test_chunked_body_without_content_length_is_capped` |
| Low — delimiter case | `sanitize_untrusted_text` removes `<untrusted_evidence>` and `</untrusted_evidence>` ignoring case and whitespace inside the tag | `test_evidence_delimiter_ignores_case_and_interior_space` |
| Low — Compose password | `docker-compose.yml` requires `VERITY_POSTGRES_PASSWORD` and does not contain a password | `test_compose_file_does_not_embed_the_database_password` |

The explanation schema still has no verdict field. A provider that returns one is discarded, and `restore_verdict` writes the saved verdict back. The re-query cap remains 2 and is still enforced only in the controller. No authentication was added.
