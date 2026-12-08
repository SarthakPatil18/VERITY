# Investigation

An investigation scores one alert flow, optionally reads related flows, and records a verdict. Related flows do not change the classifier score. They can change `FINALIZE` versus `NEEDS_REVIEW` when calibrated confidence is borderline.

The exact gap statuses are in [evidence_sufficiency.md](evidence_sufficiency.md). This page is the workflow around that table.

## Evidence retrieval

Retrieval uses fields that exist on a CICFlowMeter export: source IP, destination IP, ports, protocol, and timestamp. It does not invent user, host, or endpoint logs.

| Action | What it returns |
| --- | --- |
| Initial | The alert flow |
| `same_source_ip` | Other flows from that source IP |
| `same_destination_ip` | Other flows to that destination IP |
| `same_conversation` | Other flows with both IPs |
| `temporal_neighborhood` | Flows that share an endpoint and fall inside the capture-clock window (default 300 seconds) |

Operational re-query uses only `same_source_ip` and then `same_destination_ip`. Conversation is the intersection of those two. The public timestamps are often too coarse to treat the time window as its own re-query step. The oracle still requests every implemented relationship in one call.

Each record keeps an evidence id, source file, source row, timestamp when it parsed, retrieval round, action, reason, and relationship. Duplicate ids are dropped. Each action is capped (`VERITY_MAX_EVIDENCE_PER_ACTION`, default 50). The oracle cap is separate (default 200). An empty result is an empty list, not an error. A missing alert flow is a retrieval failure.

When a split is in force, retrieval sees only that split. Grouping by source IP keeps a host's flows together, so source context usually survives. Destination context often does not, because other hosts are in other splits. That under-retrieval is leakage control. Report it as a limitation.

`MachineLearningCSV` has no IP columns. Ingestion still trains a baseline, records `stratified_row_no_session_key`, and disables relational retrieval. Do not describe that split as session-aware.

Evidence text is data. The explanation path does not execute it. See [explanation.md](explanation.md).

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

`ml_baseline` does not retrieve. A model failure or a failed initial retrieval still commits `NEEDS_REVIEW` when the investigation has started. An invalid alert is HTTP 422 and does not insert a row. An illegal edge raises `invalid_investigation_state` and is not appended.

The verdict row is committed at `VERDICT_RECORDED`, before explanation. Explanation failure skips `EXPLAINED`, sets `explanation_error`, and still reaches `COMPLETED`. The verdict fields are restored if the in-memory record changed.

## Re-query policy

Bands use `VERITY_FINALIZE_CONFIDENCE` (default 0.85) and `VERITY_REVIEW_CONFIDENCE` (default 0.55). Exactly 0.55 is borderline.

| Band | Outcome | Further retrieval |
| --- | --- | --- |
| High | `FINALIZE`, `high_calibrated_confidence` | none |
| Low | `NEEDS_REVIEW`, `low_calibrated_confidence` | none |
| Uncalibrated | `NEEDS_REVIEW`, `uncalibrated_score` | none |
| Borderline | Depends on the two required gaps | at most two rounds |

The alert flow is collected before the band is known. A high or low band does not then request more flows.

For a borderline case the controller may request `same_source_ip` and then `same_destination_ip`, only when that gap is `open` (the IP exists and the store reports unseen candidates). A missing IP, an empty result, a duplicate id, or a record that does not share the requested IP does not close the gap. Those become `NEEDS_REVIEW` with `missing_endpoint`, `no_new_evidence`, or `contradictory_evidence`. A store that has the endpoint and no candidates is `unavailable` and can finalize as `borderline_context_resolved`.

The controller is the only component that increments the round count. The cap is 2 even if a caller passes a larger number, and it is checked again before each round. The baseline condition does not use this table. It records the classifier label.

`investigation_no_requery` and `oracle_retrieval` run the same policy with re-query disabled. An unresolved borderline case is then `NEEDS_REVIEW` with `context_not_retrieved` rather than another fetch. The oracle has already filled what the store can show.

## Verdict and provenance

`verdict` is `BENIGN`, `MALICIOUS`, or `NEEDS_REVIEW`.

Stored beside it, and not writable by the explanation:

| Field | Meaning |
| --- | --- |
| `predicted_label` | Classifier label, `BENIGN` or `MALICIOUS` |
| `raw_scores` | Base `predict_proba`. Not a calibrated probability |
| `calibrated_confidence` | Calibrated probability of the predicted class, or null |
| `calibrated_probabilities` | Both classes, or null |
| `is_calibrated` | Whether a calibrator produced the confidence |
| `decision_reason` | The policy reason, for example `high_calibrated_confidence` |

Provenance on the same record:

| Field | Meaning |
| --- | --- |
| `evidence` | Accepted records, with source file, source row, action, and relationship |
| `evidence_ids` | Distinct ids. Duplicates are not repeated |
| `retrieval_actions` | Actions that ran |
| `history` | State events, including retrieval reasons and rejected ids |
| `requery_rounds` | Additional rounds. The initial alert flow is not one of these |
| `retrieval_operations` | Retrieval calls |
| `retrieval_failures` | Failed retrieval calls |
| `model_name`, `model_version`, `dataset_version` | What was used |
| `explanation` or `explanation_error` | Read-only text, or why it was not stored |

`NEEDS_REVIEW` is a disposition. It is not a third classifier class. `strict_accuracy` counts it as incorrect. Classification metrics on a run use finalized verdicts only.
