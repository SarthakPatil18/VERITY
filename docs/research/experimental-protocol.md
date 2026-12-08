# Experimental protocol

This is the protocol for a VERITY run. It does not contain results. A number in an experiment row was computed from that run. A synthetic fixture is not a CICIDS2017 result, and a null difference between conditions is a valid outcome.

The question and the four comparisons are in [research methodology](../research_methodology.md). The fidelity gap is defined in [ADR 0005](../decisions/0005-fidelity-gap.md). Evidence sufficiency is in [evidence sufficiency](../evidence_sufficiency.md).

## Conditions

Run all four on the same dataset version, the same model version, the same split, and the same seed:

| Condition | What it is |
| --- | --- |
| `ml_baseline` | The logistic regression label. No retrieval |
| `investigation_no_requery` | The stopping policy, with re-query disabled |
| `investigation_bounded_requery` | The same policy, at most two re-query rounds |
| `oracle_retrieval` | One neighborhood retrieval, then the same policy with re-query disabled |

`oracle_retrieval` is an upper bound on how much related-flow context the store can show. It is not an upper bound on accuracy. The model never sees the retrieved flows, and the oracle never reads a label.

The cohort is the same for every condition. Evidence ids in the requested split are sorted, shuffled with the experiment seed, and then cut by `--limit` when a limit is set. The shuffle does not read labels. Each stored run records the ordered ids and `cohort_sha256`. Two runs with the same dataset content hash, split, seed, and limit have the same cohort.

## What a stored run records

A new row is inserted. A later run does not update that row.

Configuration, on the experiment:

- dataset id, dataset version, content hash
- split name, strategy, algorithm version, split seed, and split counts
- experiment seed, split seed, and model seed
- model id, model version, algorithm, calibration method, artifact hash
- thresholds, re-query cap, explanation provider, faithfulness sample size, and limit
- retrieval cap per action, oracle cap, and temporal window
- Python, NumPy, and scikit-learn versions used for that process
- the condition claim, including the oracle wording above
- `run_fingerprint` and the ordered cohort

The fingerprint includes the retrieval caps, the temporal window, the calibration method, the artifact hash, and those runtime versions. Changing one of them stores a new row. It does not modify the earlier row.

Each included case:

- classifier predicted label, raw P(MALICIOUS), calibrated confidence, and calibrated P(MALICIOUS)
- evidence ids, and for each accepted record the source file, source row, relationship, action, round, and retrieval reason
- re-query rounds, and the policy reason recorded for each re-query
- final verdict and decision reason
- investigation latency (`duration_ms`, through explanation) and the sum of per-retrieval `latency_ms`
- retrieval operations, retrieval failures, and evidence count
- explanation provider, explanation error, and the perturbation result when fidelity was computed
- the evidence ids that entered the fidelity sample
- the ground-truth label, joined after the controller returns

Addresses and feature values stay on the investigation row. The case line does not copy them.

Excluded cases stay in the case list with `included: false` and a reason. They are not in the classification denominator.

## Metrics

Classification is computed on finalized verdicts only (`BENIGN` or `MALICIOUS`). `NEEDS_REVIEW` is not forced into a class. `strict_accuracy` counts it as incorrect. `needs_review_rate` and `finalization_rate` use the included cases.

- accuracy, precision, recall, macro F1
- per-class recall, and the other per-class figures stored beside it
- false-positive rate
- confusion matrix with labels `[BENIGN, MALICIOUS]`

Calibration, only for cases that have both a raw score and a calibrated probability:

- Brier score of calibrated P(MALICIOUS)
- Brier score of the base `predict_proba`, labeled uncalibrated
- reliability bins and expected calibration error

Investigation:

- `needs_review_rate` and `finalization_rate`
- retrieval operations, per investigation and in total
- evidence volume and mean evidence count
- mean re-query rounds
- mean and median investigation latency
- mean and total retrieval latency, summed from retrieval events and not from the explanation
- retrieval failure rate

Explanation, on at most `faithfulness_sample_size` cases:

- mean fidelity gap, `FG = CFI - IFI`, from ADR 0005
- mean influential-feature impact and mean control-feature impact
- per-case perturbation deltas
- the evidence ids in that fidelity sample, in cohort order
- explanation failure count

`llm_cost` is null. Do not fill it in.

The template provider cites logistic coefficients. A fidelity gap on that explanation checks the perturbation code. It is not an evaluation of a language model.

## Repeat runs

The same fingerprint is refused while a completed or running row exists. The fingerprint covers the dataset, model, calibration method, artifact hash, condition, seeds, split, limit, thresholds, re-query cap, retrieval caps, temporal window, provider, faithfulness sample size, runtime versions, and cohort. The existing row is not modified. `--allow-repeat` stores a second row beside it. A failed row does not block a retry. A repeat with the same model and template provider can match verdicts and labels. Mean wall-clock latency can differ.

Do not delete an experiment in order to replace its metrics.

## Commands

From the repository root, after the CSVs are on disk. These commands do not produce a number until they finish, and this document does not quote one.

```bash
python scripts/inspect_dataset.py --csv data/cicids2017
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test \
  --seed 42
```

Omit `--condition` to run `ml_baseline`, `investigation_no_requery`, `investigation_bounded_requery`, and `oracle_retrieval`. Use `--condition` to run one of them. Use `--limit` only for a smoke run; the stored limitations say the run was partial. Use `--allow-repeat` only when a second stored copy is intended.

```bash
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --condition oracle_retrieval \
  --split test \
  --seed 42 \
  --allow-repeat
```

Validation is for debugging. Say so if it is used. Do not report a training-split experiment as a result.

Export one stored row without changing it. The JSON is that row, including the case log. It is not a new result.

```bash
python scripts/export_experiment.py --experiment-id <experiment-id> --output experiments/<experiment-id>.json
```

Omit `--output` to write the same JSON to stdout. Compare conditions only after the exports show the same `cohort_sha256`, dataset version, model version, artifact hash, thresholds, retrieval caps, and temporal window.

## Interpretation

- Compare conditions only when `cohort_sha256`, dataset version, model version, artifact hash, thresholds, retrieval caps, and temporal window match.
- Do not read a change in finalized-set accuracy as a better classifier. The score is the alert flow in every condition.
- Do not read the oracle as accuracy given the label.
- Do not fill a missing cell from another condition or from a paper.
