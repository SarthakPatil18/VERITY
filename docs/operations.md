# Operations

Local research setup. This process does not authenticate callers and is not a production SOC control.

## Security limitations

- Anyone who can reach the port can ingest a dataset the process is allowed to read, train a model, and read investigation rows. Bind it to `127.0.0.1`.
- There is no authentication and no caller identity.
- There is no multipart upload. CSVs must already sit in `VERITY_DATA_DIR`. Paths are confined to that directory. A symlink that resolves outside it is rejected.
- State-changing requests that send `Sec-Fetch-Site` with a value other than `same-origin` or `none` are rejected. Requests that omit the header are allowed. That is safe only because there is no cookie session.
- CORS is off unless `VERITY_CORS_ORIGINS` is set. Credentials are not allowed.
- Error bodies use `{"error": {"code", "message"}}`. They do not include a stack trace or a database URL.
- Logs redact common API-key shapes and passwords in database URLs. Do not point the process at a log collector that stores raw request headers.
- Model files are joblib and frames are pickle. They are loaded only from the artifact directory. Replacing a file on disk is enough to run code at the next load. Do not accept those files from an untrusted upload.
- Ground-truth labels are not on alert or investigation responses. They are on the experiment case log, joined after the investigation. `GET /api/v1/experiments` omits that log.
- Retrieved flow text is untrusted data. The explanation prompt puts it inside `<untrusted_evidence>` and does not execute it.
- The optional HTTP explanation provider sends `VERITY_LLM_API_KEY` as a header. The key is not required for the default template provider.

See [ADR 0006](decisions/0006-local-research-security.md).

## Environment variables

Every setting uses the prefix `VERITY_`. Copy `.env.example` to `.env`. `.env` is not committed.

| Variable | Default | Role |
| --- | --- | --- |
| `VERITY_ENVIRONMENT` | `local` | Label on `/health` and `/health/ready` |
| `VERITY_LOG_LEVEL` | `INFO` | Python log level |
| `VERITY_LOG_DIR` | `./logs` | Log directory |
| `VERITY_DATABASE_URL` | `sqlite:///./artifacts/verity.db` | SQLAlchemy URL |
| `VERITY_ARTIFACT_DIR` | `./artifacts` | Frames and model files |
| `VERITY_DATA_DIR` | `./data` | CSV directory the API may read |
| `VERITY_AUTO_CREATE_TABLES` | `true` | `create_all` on startup |
| `VERITY_HOST` | `127.0.0.1` | Bind address for `verity-api` |
| `VERITY_PORT` | `8741` | Port for `verity-api` |
| `VERITY_MAX_REQUERY_ROUNDS` | `2` | `0`, `1`, or `2`. The controller never exceeds 2 |
| `VERITY_FINALIZE_CONFIDENCE` | `0.85` | High band |
| `VERITY_REVIEW_CONFIDENCE` | `0.55` | Low band starts below this |
| `VERITY_TEMPORAL_WINDOW_SECONDS` | `300` | Capture-clock window |
| `VERITY_MAX_EVIDENCE_PER_ACTION` | `50` | Cap for one retrieval action |
| `VERITY_ORACLE_MAX_EVIDENCE` | `200` | Cap for the oracle neighborhood |
| `VERITY_MAX_DATASET_BYTES` | `2000000000` | Total CSV size |
| `VERITY_MAX_REQUEST_BYTES` | `2000000` | Declared JSON body size |
| `VERITY_TRAIN_FRACTION` | `0.70` | Train share |
| `VERITY_VALIDATION_FRACTION` | `0.15` | Validation share. The rest is test |
| `VERITY_RANDOM_SEED` | `42` | Default seed |
| `VERITY_CORS_ORIGINS` | empty | Comma-separated origins. Empty disables CORS |
| `VERITY_LLM_PROVIDER` | `template` | `template` or `openai_compatible` |
| `VERITY_LLM_BASE_URL` | empty | HTTP provider only |
| `VERITY_LLM_API_KEY` | empty | HTTP provider only. Not required for CI or local template use |
| `VERITY_LLM_MODEL` | empty | HTTP provider only |
| `VERITY_LLM_TIMEOUT_SECONDS` | `30` | HTTP provider timeout |
| `VERITY_LLM_MAX_RETRIES` | `1` | `0` to `2` |

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8741
```

Checks:

```bash
curl -s http://127.0.0.1:8741/api/v1/health/live
curl -s http://127.0.0.1:8741/api/v1/health/ready
bash scripts/ci.sh
```

`scripts/ci.sh` uses a temporary SQLite file, the template explanation provider, and the synthetic fixtures. It does not download CICIDS2017 and does not need an API key. See [ci.md](ci.md).

OpenAPI is at `http://127.0.0.1:8741/docs`. The written contract is [api.md](api.md).

## Database setup

SQLite is created as a file at `VERITY_DATABASE_URL` when that path's directory exists. `alembic upgrade head` creates the six tables. With `VERITY_AUTO_CREATE_TABLES=true`, startup also calls `create_all`. Use one of those, and set `VERITY_AUTO_CREATE_TABLES=false` when Alembic should be the only writer of schema.

`alembic downgrade base` drops the six application tables. Do not run it against a database you need to keep.

Frames and models still need `VERITY_ARTIFACT_DIR` on disk. Back up that directory with the SQLite file. Deleting the directory leaves rows that point at missing files (`model_not_ready` on the next load).

PostgreSQL is not verified here. [deployment.md](deployment.md) describes a Compose file and the unchecked command. Do not report that engine as tested until `alembic upgrade head` and `pytest` have been run against it.

## Troubleshooting

| Symptom | What it usually means |
| --- | --- |
| HTTP 400 `dataset_invalid` | The path left `VERITY_DATA_DIR`, was not a CSV, or the file failed validation |
| HTTP 404 | The dataset, model, alert, investigation, or experiment id is not in this database |
| HTTP 409 `conflict` | That dataset id is already registered, or an experiment with the same fingerprint is already stored |
| HTTP 409 `model_not_ready` | The joblib file is missing, unreadable, or its hash does not match |
| HTTP 413 | `Content-Length` is above `VERITY_MAX_REQUEST_BYTES` |
| HTTP 422 | The JSON does not match the schema. Ground-truth keys on an alert are rejected here |
| HTTP 403 | `Sec-Fetch-Site` was present and was not `same-origin` or `none` |
| HTTP 503 `database_unavailable` | The SQL connection failed. The body does not include the URL |
| Health `database: unavailable` | Readiness failed. Liveness can still be `ok` |
| `explanation_error` set and a verdict present | The explanation failed after the verdict was saved. That is the intended outcome |
| Retrieval disabled, split `stratified_row_no_session_key` | The CSV had no usable source IP |
| Empty investigation evidence | The alert flow was missing, or the split has no neighbor in the same split |
| Alembic and the running app disagree | An old SQLite file was created before a schema change. `create_all` will not alter it. Use a new file or a new revision |
| Port already in use | Something else is bound to 8741. The CI script uses `VERITY_CI_PORT` (default 8891) |

## Known limitations

- No authentication, no frontend, and no job queue. Ingest and training run inside the request.
- No CICIDS2017 files are shipped, and no CICIDS2017 metric is shipped. A number in an experiment row belongs to that run.
- A run that shows no accuracy difference across conditions is a valid result. The score is the alert flow in every condition. The oracle is a bound on retrieved context, not on accuracy.
- PostgreSQL has not been executed in this workspace.
- Destination port and protocol are features. Destination port can proxy for services used by particular attacks.
- Timestamps are naive capture-clock values. They are not verified UTC.
- The default explanation is a template over logistic contributions. A negative fidelity gap on that template checks the implementation. It is not a measured claim that a language-model explanation is faithful.
- `llm_cost` is null. Token counts are stored only when a provider returns them.
- LANL is not loaded.
- Pickle and joblib artifacts execute on load.
