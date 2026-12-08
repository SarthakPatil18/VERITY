# Experiment protocol

## Setup

1. Place CICIDS2017 CSVs under `data/` and ingest them with a chosen `dataset_id` and seed. Record the content hash from the dataset status.
2. Train `logistic_baseline` with the same seed. Record the model id and version (`1.` plus the artifact hash prefix).
3. Run each condition on the **test** split. Use `validation` only for debugging, and say so. Do not report a training-split experiment as a result.

```bash
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test \
  --seed 42
```

A non-null `--limit` is allowed for a smoke run. The experiment limitations state the limit. Do not drop that sentence when quoting the metrics.

## Conditions

Run all four, with the same dataset version, model version, seed, and thresholds:

- `ml_baseline`
- `investigation_no_requery`
- `investigation_bounded_requery`
- `oracle_retrieval`

Thresholds default to finalize at 0.85 and review below 0.55. Exactly 0.55 is borderline. The re-query cap is 2. Changing them changes the experiment and must be written down. Evidence sufficiency is scored separately from those bands; see [evidence_sufficiency.md](evidence_sufficiency.md).

## Metrics computed from the run

Classification, on finalized verdicts only (positive class `MALICIOUS`):

- accuracy, macro precision, macro recall, macro F1
- per-class precision, recall, F1, and support
- malicious precision and recall
- false-positive rate = false `MALICIOUS` verdicts / `BENIGN` support
- confusion matrix with labels `[BENIGN, MALICIOUS]`

`strict_accuracy` treats `NEEDS_REVIEW` as not equal to the ground-truth class. `referral_rate` is the fraction of `NEEDS_REVIEW`.

Calibration, where a calibrated P(`MALICIOUS`) exists:

- Brier score of the calibrated probability
- Brier score of the base `predict_proba`, labeled uncalibrated
- reliability bins
- expected calibration error: the count-weighted mean absolute gap inside those bins

The expected calibration error is a diagnostic of the scored split. It is not, by itself, a CICIDS2017 finding.

Investigation efficiency:

- mean and median latency
- mean re-query rounds, evidence count, and retrieval operations
- fraction of alerts with a retrieval failure
- language-model call count, failure count, and token total when the provider returns usage
- `llm_cost` is null. Do not replace it with a guessed price

Explanation, on a sample of at most `faithfulness_sample_size` cases that cite model features:

- mean fidelity gap, using the formula in ADR 0005
- the formula string is stored next to the number

## Stored with every experiment

Dataset version, model version, seed, condition, full config (thresholds, cap, provider, limit, split), start and end timestamps, metrics, limitations, investigation ids, and an error string if the run failed.

If every alert fails, the experiment status is `FAILED` and no metrics document is presented as a result. If some alerts fail, the run can complete and the failure count is a limitation.

## Interpretation guardrails

- Do not compare a limited run with a full-split run without saying which is which.
- Do not attribute a change in finalized-set accuracy to a better classifier if the score was not retrained. The finalized set can change because borderline cases moved between review and a recorded label.
- Do not read the oracle as "accuracy if we knew the label." It never receives the label.
- Do not treat a template fidelity gap as an evaluation of an LLM explanation.
