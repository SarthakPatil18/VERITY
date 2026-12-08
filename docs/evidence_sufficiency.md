# Evidence sufficiency

Classifier confidence, evidence sufficiency, and the investigation outcome are three separate values. A high score does not mark a gap retrieved. A retrieved neighbor does not change the score. The outcome is the stopping decision.

## Confidence bands

`calibrated_confidence` is the calibrated probability of the predicted class. `raw_scores` stay on the investigation and are not used as the band.

| Band | Rule | Outcome | Further retrieval |
| --- | --- | --- | --- |
| `high` | calibrated confidence ≥ 0.85 | `FINALIZE`, reason `high_calibrated_confidence` | none |
| `borderline` | 0.55 ≤ calibrated confidence < 0.85 | depends on the gaps below | at most two rounds |
| `low` | calibrated confidence < 0.55 | `NEEDS_REVIEW`, reason `low_calibrated_confidence` | none |
| `uncalibrated` | `is_calibrated` is false, or calibrated confidence is absent | `NEEDS_REVIEW`, reason `uncalibrated_score` | none |

Exactly 0.55 is borderline. The defaults are `finalize_confidence` and `review_confidence`. The baseline condition does not use this table: it records the classifier label and does not retrieve.

The alert flow is collected before prediction on every investigation condition, because the band is not known until the model returns. That collection is the subject of the investigation. A low or high band does not then call `additional`.

## Required gaps

The required gaps are `same_source_ip` and `same_destination_ip`. Each has one status:

| Status | Meaning |
| --- | --- |
| `retrieved` | At least one accepted record has this relationship and shares the alert's IP for it |
| `open` | The alert has that IP, and the store reports unseen candidates |
| `unavailable` | The alert has that IP, and the store reports no unseen candidates |
| `attempted_empty` | The action ran and returned no new accepted record, and the records it did return were not contradictory |
| `missing_endpoint` | The alert and its alert-flow record have no IP for this relationship |
| `contradictory` | The action returned records, and none of them satisfy the relationship |

`evidence_count` is the number of distinct evidence ids in the accepted list. A duplicate id is not a second piece of evidence.

An accepted record must be new and must match its relationship:

- `same_source_ip`: `source_ip` equals the alert source IP.
- `same_destination_ip`: `destination_ip` equals the alert destination IP.
- `same_conversation`: both IPs match.
- `temporal_neighborhood`: the source IP matches or the destination IP matches.
- `alert_flow`: the alert flow itself.

The alert's own evidence id returned again is a duplicate, not new context. A record with the wrong IP, or with the IP missing, is contradictory. It is named in the history (`contradictory_ids`) and is not added to the evidence list. Contradiction is a relationship mismatch. It is not a disagreement between labels. Labels are not available on this path.

## Borderline outcome

Evaluated in this order after the band is borderline:

1. An `open` gap, re-query enabled, and fewer than two rounds already used: `REQUERY`. Source context is requested before destination context. A `missing_endpoint` gap is not requested.
2. Any required gap `contradictory`: `NEEDS_REVIEW`, reason `contradictory_evidence`.
3. Any required gap `attempted_empty`: `NEEDS_REVIEW`, reason `no_new_evidence`.
4. Any required gap `missing_endpoint`: `NEEDS_REVIEW`, reason `missing_endpoint`.
5. Any required gap still `open`: `NEEDS_REVIEW`, reason `requery_budget_exhausted` when re-query is enabled, otherwise `context_not_retrieved`.
6. Otherwise both gaps are `retrieved` or `unavailable`: `FINALIZE`, reason `borderline_context_resolved`.

`unavailable` means the store was asked and had no other flow. `missing_endpoint` means the question could not be asked. Those are not the same, and only the first can finalize a borderline case.

The controller clamps the round count to 2 before it calls the retriever, including when the caller asked for more. A repeated action in the same investigation is `duplicate_requery_request` and `NEEDS_REVIEW`. An action outside the allow-list is `action_not_permitted` and `NEEDS_REVIEW`. A retrieval exception, or a result that carries an error, is `retrieval_failure` and `NEEDS_REVIEW`. The prediction, when one exists, is kept.

## Provenance and explanation

Each accepted record keeps its evidence id, source file, source row, timestamp when one parsed, retrieval round, retrieval action, retrieval reason, and relationship. Every retrieval history event records `retrieval_reason`, the accepted count, duplicate ids, and contradictory ids.

The verdict, raw scores, calibrated confidence, and decision reason are saved before the explanation runs. The explanation cannot write those fields. If it fails, the saved verdict is restored and `explanation_error` is set.
