# Training

The baseline is class-weighted logistic regression on numeric flow features. There is no hyperparameter search and no second model class in this repository.

## Fit

```bash
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42
```

The script ingests the CSV, fits the model, and writes `artifacts/models/<model-id>.joblib`. The same fit is `POST /api/v1/models/train`:

```json
{"dataset_id": "cicids2017", "name": "logistic_baseline", "seed": 42, "calibration": "sigmoid"}
```

`calibration` is `sigmoid` or `isotonic`. Training is synchronous. The HTTP call holds the worker until the fit finishes. The test metrics in the response are the score of that frozen model. They are not a published CICIDS2017 result, and they were not used to choose a penalty or a `C`.

Evaluate again without refitting:

```bash
python scripts/evaluate_baseline.py --model-id <model-id> --split test
```

`split` may be `train`, `validation`, or `test`. A train evaluation is stored with a warning. Do not report it as a held-out result.

## What is fit, and on which rows

1. Constant columns are dropped using the training split only.
2. A median imputer and a standard scaler are fit on training rows only. They live inside the saved scikit-learn pipeline.
3. Logistic regression with `class_weight="balanced"` is fit on the training rows. The training class counts are stored. Rows are not resampled.
4. The calibrator is fit on validation decision scores, with the same seed.
5. Test rows are scored after the model is frozen.

Feature order is the known CICFlowMeter list, then any other allowed numeric name in the order the caller passed it. Identifiers and the label are refused. Destination port and protocol remain features. Destination port can stand in for a service used by a particular attack script. That limitation is stored on the model.

A non-finite alert feature is treated as missing and imputed. An unknown key is ignored. A missing required feature is an error.

The artifact records a schema version, the feature list, the feature order, and the calibrator type. Loading it checks those, and checks the file hash when the caller has the stored digest. A missing or mismatched file raises `model_not_ready`.

## Calibration

`raw_scores` are the base estimator's `predict_proba`. They are not treated as calibrated probabilities, including when the base model is already a logistic regression. Class weighting is why a second map is fit.

The default calibrator is Platt scaling: a logistic regression from the validation decision scores to a probability (`sigmoid`). Isotonic regression is available and is not the default. It is refused unless the validation split has at least 20 rows and at least 5 rows of each class. Below that floor the fit is a step function on too few points, so training raises `calibration_failed` and does not fall back to Platt. A validation split that meets the floor but has fewer than one minority row for every five majority rows still fits. The model limitations record that imbalance. They do not say which method is more accurate.

`calibrated_confidence` is set only when a calibrator exists. It is the calibrated probability of the predicted class. `calibrated_probabilities` holds both classes. The predicted label, when a calibrator exists, is the class with calibrated probability at least 0.5.

The investigation policy reads `calibrated_confidence`. It does not read `raw_scores` as the band. If there is no calibrator, investigation conditions return `NEEDS_REVIEW` with reason `uncalibrated_score`. The baseline condition still emits the classifier label and sets `is_calibrated` to false.

Both Brier scores are stored when both probabilities exist. Expected calibration error is the count-weighted mean absolute gap of equal-width bins on `[0, 1]`. Empty bins are omitted. That number describes the split that was scored. See [ADR 0004](decisions/0004-platt-calibration.md).
