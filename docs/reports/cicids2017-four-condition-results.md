# CICIDS2017 four-condition results

Checked 9 December 2026. Status: **not run**.

No condition was executed. The machine-readable record is [cicids2017-four-condition-results.json](cicids2017-four-condition-results.json). It contains no metric values.

The blocker is the dataset check: `data/cicids2017` is missing, so there is no frozen model, no shared test cohort, and no `cohort_sha256`. `scripts/run_experiments.py` was not started. No experiment row was stored. No export was written under `experiments/`.

## Conditions

| Condition | Run |
| --- | --- |
| `ml_baseline` | Not run |
| `investigation_no_requery` | Not run |
| `investigation_bounded_requery` | Not run |
| `oracle_retrieval` | Not run |

The same eligible test cases, the same model, and the same split were not available to share. Nothing was excluded from a cohort, because no cohort was built.

## How NEEDS_REVIEW is handled

This is the rule in `app/evaluation/metrics.py` and [the experimental protocol](../research/experimental-protocol.md). It was not applied to CICIDS2017 rows.

- `NEEDS_REVIEW` is not a third class and is not marked correct or incorrect by itself.
- Accuracy, precision, recall, F1, false-positive rate, and the confusion matrix use finalized verdicts only (`BENIGN` or `MALICIOUS`).
- `needs_review_rate` is the share of included cases with verdict `NEEDS_REVIEW`.
- `finalization_rate` is the share that received `BENIGN` or `MALICIOUS`.
- `strict_accuracy` counts a `NEEDS_REVIEW` verdict as not equal to the ground-truth label, so a referral lowers that score. It is a separate number from finalized-set accuracy.
- Retrieved flows do not change the classifier score. They can only move a borderline case between a finalized label and `NEEDS_REVIEW`.
- Labels are joined after the controller returns. They are not an input to retrieval.

No rate from this rule was computed.

## Requested measures

Every item below is not measured. The current efficiency report stores mean and median investigation latency and total retrieval latency. It does not store a P95 latency or a separate explanation latency. `llm_cost` stays null unless a price table is supplied. The default explanation provider is `template`, which is not an LLM and does not report tokens.

| Measure | Result |
| --- | --- |
| Accuracy, precision, recall, F1 | Not measured |
| PR-AUC | Not measured. The experiment metrics do not compute it |
| False-positive rate | Not measured |
| False-negative rate | Not measured. The confusion matrix can yield it later; it is not a stored field |
| Finalization rate and NEEDS_REVIEW rate | Not measured |
| Evidence retrieved, re-query reasons, retrieval counts | Not measured |
| Mean, median, and P95 investigation latency | Not measured. P95 is not implemented |
| Retrieval latency and explanation latency | Not measured. Explanation time is inside `duration_ms`, not a separate field |
| Token usage and cost | Not measured. No provider was called. Cost stays null |
| Explanation faithfulness and Fidelity Gap | Not measured |

False positives and false negatives were not counted.

## Failures

The only failure is the missing dataset. There is no per-alert failure list.

## Reproducibility

No seed was consumed. No model id exists. Compare conditions only after four exports share `cohort_sha256`, dataset version, model version, artifact hash, thresholds, retrieval caps, and temporal window. That comparison cannot be done yet.
