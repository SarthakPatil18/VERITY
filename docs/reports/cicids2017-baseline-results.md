# CICIDS2017 baseline results

Checked 9 December 2026. Status: **not run**.

The dataset check in [cicids2017-dataset-validation.md](cicids2017-dataset-validation.md) is `blocked`. `data/cicids2017` does not exist. `data/` has no CSV files. No file was parsed, so no class counts exist.

`scripts/train_baseline.py` was not executed. No model artifact was written. No row was scored. This page has no accuracy, precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix, calibration score, training time, or prediction time. Those cells are omitted on purpose. A blank is not a zero.

## What was not measured

| Requested item | Result |
| --- | --- |
| Dataset size | Not measured |
| Train, validation, and test sizes | Not measured |
| Class distribution | Not measured |
| Accuracy, precision, recall, F1 | Not measured |
| Per-class metrics, including the minority class | Not measured |
| ROC-AUC | Not measured. The current trainer does not compute it |
| PR-AUC | Not measured. The current trainer does not compute it |
| Confusion matrix | Not measured |
| Calibration metrics | Not measured |
| Training time | Not measured |
| Prediction time | Not measured |

The existing trainer, when it does run, fits class-weighted logistic regression on the training split only, fits Platt scaling (`sigmoid`) on validation decision scores only, and scores the test split after both are frozen. It stores `classification_calibrated_threshold`, `classification_uncalibrated_threshold`, a calibration report, `n_train`, `n_validation`, `n_test`, the seed, and the split strategy. It does not store ROC-AUC or PR-AUC. None of those stored fields were produced today.

Labels stay out of the feature list in `train_baseline`. That code was not changed. Source-IP grouping was not applied, because there were no rows. There was no fallback split to document from a real file.

## Seeds

No split was drawn. The command that would have used seed 42 was not started.

## Generalization

A single split was not scored. This page does not claim that the baseline generalizes.

## Next command, after the CSVs are on disk

```bash
python scripts/validate_cicids2017.py --csv data/cicids2017
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42
```

Do not fill the table above from a paper or from the synthetic tests.
