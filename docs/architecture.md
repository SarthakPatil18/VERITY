# Architecture

VERITY is a single Python process. The HTTP layer is thin. The investigation controller is the state machine. Dataset frames and model files stay on disk.

## Lifecycle

States recorded in the investigation history:

1. `CREATED` — a row exists.
2. `VALIDATED` — the alert has features and no ground-truth keys.
3. `EVIDENCE_COLLECTED` — initial flow, a re-query batch, or the oracle neighborhood.
4. `PREDICTED` — the baseline scored the alert flow.
5. `ASSESSED` — the stopping policy returned a decision.
6. `REQUERYING` — a permitted action was accepted by the controller.
7. `VERDICT_RECORDED` — the verdict row was committed.
8. `EXPLAINED` — a structured explanation was stored.
9. `COMPLETED` — the record is closed. Explanation failure skips `EXPLAINED` and still completes.

`ml_baseline` skips retrieval. A model failure or a failed initial retrieval still commits `NEEDS_REVIEW` when the investigation has already started. An invalid alert raises before a row is inserted. An illegal state edge raises `invalid_investigation_state` and is not appended to the history.

The stopping policy reads classifier confidence and evidence sufficiency as separate inputs. Sufficiency statuses, including a missing endpoint and contradictory records, are defined in [evidence_sufficiency.md](evidence_sufficiency.md). The controller rejects a record that repeats an evidence id or that does not satisfy the relationship it claims, and it will not start a third re-query round.

## Conditions

| Condition | Retrieval | Policy |
| --- | --- | --- |
| `ml_baseline` | none | always the classifier label |
| `investigation_no_requery` | alert flow only | finalize or review, no requests |
| `investigation_bounded_requery` | alert flow, then up to two actions | source IP, then destination IP |
| `oracle_retrieval` | alert flow, then every relationship in one call | same policy, re-query disabled |

The oracle uses a higher record cap (`VERITY_ORACLE_MAX_EVIDENCE`, default 200) than an operational action (default 50). Both caps are stored indirectly through settings and should be copied into any write-up of a run. The oracle does not read labels.

## Why retrieval does not change the score

The saved model is trained on one flow. Putting neighbor aggregates into that model would be a different model, and those aggregates would have to be fit without test leakage. Until that model exists, pretending that extra flows change the probability would be a fabricated gain. The experiment therefore measures disposition (finalize versus review), retrieval cost, and the accuracy of the cases that were finalized. `strict_accuracy` counts `NEEDS_REVIEW` as incorrect so referral is visible rather than hidden.

## Modules

- `app/data/pipeline.py` loads, validates, cleans, and splits. Training and retrieval share that frame, including the split column.
- `app/models/baseline/train.py` fits the pipeline on `train` and the calibrator on `validation`.
- `app/models/prediction/service.py` returns raw scores and, separately, calibrated probabilities.
- `app/data/evidence_store/store.py` indexes IP and time relationships.
- `app/agents/retrieval/retriever.py` returns public evidence only.
- `app/agents/reasoning/policy.py` is the stopping rule. It is deterministic and does not call a model.
- `app/services/investigation_controller.py` enforces the action allow-list and the round cap.
- `app/services/experiment_service.py` is the component that joins ground truth, after investigations finish.
- `app/evaluation/faithfulness.py` perturbs cited features and computes the fidelity gap.

## Storage

| Data | Where |
| --- | --- |
| Dataset metadata, alerts, ground truth, investigations, experiments | SQL |
| Cleaned flows | `artifacts/datasets/<id>/flows.pkl` plus `metadata.json` |
| Model | `artifacts/models/<id>.joblib` |

Pickle and joblib files are loaded only from the artifact directory. They are not a safe interchange format for untrusted uploads.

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

## Decisions

Significant choices are in [docs/decisions](decisions/).
