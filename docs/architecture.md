# Architecture

VERITY is a single Python process. The HTTP layer validates requests and delegates. The investigation controller is the state machine. Dataset frames and model files stay on disk. There is no frontend in this repository.

```mermaid
flowchart TD
  client[HTTP client] --> api["FastAPI /api/v1"]
  api --> datasets[Dataset service]
  api --> models[Model service]
  api --> investigations[Investigation controller]
  api --> experiments[Experiment service]
  datasets --> pipeline[Data pipeline]
  models --> trainer[Logistic regression and calibrator]
  investigations --> policy[Stopping policy]
  investigations --> scorer[Score the alert flow]
  investigations --> retriever[Evidence retriever]
  retriever --> store[Evidence store]
  scorer --> artifact[Joblib artifact]
  experiments --> investigations
  datasets --> sql[(SQL metadata)]
  models --> sql
  investigations --> sql
  experiments --> sql
  pipeline --> files[Pickle frames]
  trainer --> files
```

The classifier scores the alert flow only. The retriever never passes neighbor features into the model. The experiment service joins ground truth after the controller returns.

## Lifecycle

```mermaid
stateDiagram-v2
  [*] --> CREATED
  CREATED --> VALIDATED
  VALIDATED --> EVIDENCE_COLLECTED
  VALIDATED --> PREDICTED
  EVIDENCE_COLLECTED --> PREDICTED
  PREDICTED --> ASSESSED
  ASSESSED --> REQUERYING
  ASSESSED --> VERDICT_RECORDED
  REQUERYING --> EVIDENCE_COLLECTED
  VERDICT_RECORDED --> EXPLAINED
  VERDICT_RECORDED --> COMPLETED
  EXPLAINED --> COMPLETED
```

The diagram is the path that finishes a normal investigation. After a row exists, a model or retrieval failure can record `VERDICT_RECORDED` with `NEEDS_REVIEW` without visiting every state in between.

`ml_baseline` skips retrieval. A model failure or a failed initial retrieval still commits `NEEDS_REVIEW` when the investigation has already started. An invalid alert raises before a row is inserted. An illegal state edge raises `invalid_investigation_state` and is not appended to the history.

The stopping policy reads classifier confidence and evidence sufficiency as separate inputs. Statuses, including a missing endpoint and contradictory records, are defined in [evidence_sufficiency.md](evidence_sufficiency.md). The full walk is in [investigation.md](investigation.md). The controller rejects a record that repeats an evidence id or that does not satisfy the relationship it claims, and it will not start a third re-query round.

## Conditions

| Condition | Retrieval | Policy |
| --- | --- | --- |
| `ml_baseline` | none | always the classifier label |
| `investigation_no_requery` | alert flow only | finalize or review, no further requests |
| `investigation_bounded_requery` | alert flow, then up to two actions | source IP, then destination IP |
| `oracle_retrieval` | alert flow, then every relationship in one call | same policy, re-query disabled |

The oracle uses a higher record cap (`VERITY_ORACLE_MAX_EVIDENCE`, default 200) than an operational action (default 50). Both caps should be copied into any write-up of a run. The oracle does not read labels. It is an upper bound on related-flow context, not on accuracy. The protocol is [research/experimental-protocol.md](research/experimental-protocol.md).

## Why retrieval does not change the score

The saved model is trained on one flow. Putting neighbor aggregates into that model would be a different model, and those aggregates would have to be fit without test leakage. Until that model exists, treating extra flows as a change in probability would be a fabricated gain. The experiment measures disposition (finalize versus review), retrieval cost, and the accuracy of the cases that were finalized. `strict_accuracy` counts `NEEDS_REVIEW` as incorrect so referral stays visible.

## Modules

Responsibilities are listed in [modules.md](modules.md). The pieces that decide a verdict are:

- `app/data/pipeline.py` loads, validates, cleans, and splits. Training and retrieval share that frame, including the split column.
- `app/models/baseline/train.py` fits the pipeline on `train` and the calibrator on `validation`.
- `app/models/prediction/service.py` returns raw scores and, separately, calibrated probabilities.
- `app/data/evidence_store/store.py` indexes IP and time relationships.
- `app/agents/retrieval/retriever.py` returns public evidence only.
- `app/agents/reasoning/policy.py` is the stopping rule. It is deterministic and does not call a model.
- `app/services/investigation_controller.py` enforces the action allow-list and the round cap.
- `app/services/experiment_service.py` joins ground truth after investigations finish.
- `app/evaluation/faithfulness.py` perturbs cited features and computes the fidelity gap.

## Storage

| Data | Where |
| --- | --- |
| Dataset metadata, alerts, ground truth, investigations, experiments | SQL. See [database.md](database.md) |
| Cleaned flows | `artifacts/datasets/<id>/flows.csv` plus `metadata.json` (`frame_sha256`) |
| Model | `artifacts/models/<id>.joblib` |

Flow frames are CSV. The loader checks the digest and refuses a `.pkl` name or a pickle protocol header. Model files are joblib, confined to the artifact directory, and checked against the stored digest. A matching joblib file still executes, so it is not an upload format. Artifact files are owner-only.

## Failure behavior

| Failure | Result |
| --- | --- |
| Bad alert payload | HTTP 422, no investigation row |
| Unknown dataset, model, alert, or evidence id | HTTP 404 |
| Missing model artifact | HTTP 409 `model_not_ready` |
| Dataset file escapes `data/` | HTTP 400 |
| Cross-site POST with `Sec-Fetch-Site` | HTTP 403 |
| Retrieval or model failure during an investigation | `NEEDS_REVIEW`, error fields set, row kept |
| Explanation timeout, invalid JSON, or provider error | verdict kept, `explanation_error` set |

## A later frontend

This repository does not include a user interface. A client would be a separate program that calls the API. These constraints are already true of the backend:

- The contract is `/api/v1` and the OpenAPI document at `/docs`. Use relative URLs. Do not hard-code `127.0.0.1` inside a page that may be served from another host.
- There is no session and no authentication. Do not present the service as a multi-user console. A browser on another origin needs `VERITY_CORS_ORIGINS`. Credentials are not accepted. A browser on the same origin sends `Sec-Fetch-Site: same-origin`, which the write check allows.
- Ingest, training, investigation, and experiment calls finish inside the request. There is no job id to poll and no websocket.
- Render `{"error": {"code", "message"}}`. A dataset error may include `report`. Validation errors include `details` and do not include the raw body.
- Show `verdict`, `decision_reason`, `calibrated_confidence`, and `raw_scores` as separate values. `NEEDS_REVIEW` is not a third predicted class.
- Show evidence as records with source file, source row, action, and relationship. Do not treat evidence text as instructions.
- Show `explanation` as read-only. If `explanation_error` is set, the verdict is still the verdict.
- Do not expect a ground-truth label on an alert or an investigation. That label is on `GET /api/v1/experiments/{id}` only. The experiment list omits the case log.
- List calls use `limit` and `offset`. Empty lists are valid.
- Liveness can be healthy while readiness is `degraded` because the database is down.

## Decisions

Significant choices are in [docs/decisions](decisions/).
