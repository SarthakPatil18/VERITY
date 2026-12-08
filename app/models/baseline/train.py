"""Train the baseline on the training split and calibrate on validation.

Test rows are used only for the stored holdout report. They are not used to
fit the imputer, the scaler, the classifier, or the calibrator.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.core.constants import (
    ARTIFACT_SCHEMA_VERSION,
    BENIGN_LABEL,
    KNOWN_NUMERIC_FEATURES,
    MALICIOUS_LABEL,
)
from app.core.exceptions import CalibrationError, DatasetValidationError
from app.data.columns import is_blocked_model_feature
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.models.calibration.calibrator import (
    ISOTONIC_IMBALANCE_RATIO,
    MIN_ISOTONIC_PER_CLASS,
    MIN_ISOTONIC_ROWS,
    ProbabilityCalibrator,
)


@dataclass
class TrainedBaseline:
    pipeline: Pipeline
    calibrator: ProbabilityCalibrator
    metadata: dict
    metrics: dict


def train_baseline(
    frame: pd.DataFrame,
    *,
    candidate_features: list[str],
    dataset_id: str,
    dataset_version: str,
    split_strategy: str,
    limitations: list[str],
    seed: int = 42,
    calibration: str = "sigmoid",
    model_name: str = "logistic_baseline",
) -> TrainedBaseline:
    ordered = _ordered_features(candidate_features)
    required = {"split", "label_binary", *ordered}
    missing = required - set(frame.columns)
    if missing:
        raise DatasetValidationError(
            "Prepared frame is missing columns: " + ", ".join(sorted(missing))
        )

    train = frame.loc[frame["split"] == "train"]
    validation = frame.loc[frame["split"] == "validation"]
    test = frame.loc[frame["split"] == "test"]
    if train.empty or validation.empty or test.empty:
        raise DatasetValidationError("Train, validation, and test splits must all be non-empty.")

    kept, dropped_constant = _informative_features(train, ordered)
    y_train = _binary(train["label_binary"])
    y_validation = _binary(validation["label_binary"])
    y_test = _binary(test["label_binary"])
    if len(np.unique(y_train)) < 2:
        raise DatasetValidationError("The training split contains only one class.")
    if len(np.unique(y_validation)) < 2:
        raise CalibrationError(
            "The validation split contains only one class, so calibration cannot be fit."
        )

    pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(**_imputer_kwargs())),
            ("scaler", StandardScaler()),
            (
                "model",
                LogisticRegression(
                    class_weight="balanced",
                    solver="lbfgs",
                    max_iter=1000,
                    random_state=seed,
                ),
            ),
        ]
    )
    pipeline.fit(train[kept], y_train)
    _assert_fit_on_train(pipeline, len(train))
    validation_scores = pipeline.decision_function(validation[kept])
    calibrator = ProbabilityCalibrator(calibration, seed=seed).fit(validation_scores, y_validation)
    if calibrator.n_rows_ != len(validation):
        raise CalibrationError("The calibrator was not fit on the validation split alone.")

    test_raw = pipeline.predict_proba(test[kept])
    test_scores = pipeline.decision_function(test[kept])
    test_calibrated = calibrator.predict_proba(test_scores)
    classes = [int(item) for item in pipeline.named_steps["model"].classes_]
    raw_malicious = test_raw[:, classes.index(1)]
    predicted = np.where(test_calibrated[:, 1] >= 0.5, MALICIOUS_LABEL, BENIGN_LABEL)
    base_predicted = np.where(raw_malicious >= 0.5, MALICIOUS_LABEL, BENIGN_LABEL)
    y_labels = np.where(y_test == 1, MALICIOUS_LABEL, BENIGN_LABEL)

    validation_counts = {
        BENIGN_LABEL: int((y_validation == 0).sum()),
        MALICIOUS_LABEL: int((y_validation == 1).sum()),
    }
    limitations = list(limitations)
    if calibration == "isotonic":
        smaller = min(validation_counts.values())
        larger = max(validation_counts.values())
        if larger and smaller / larger < ISOTONIC_IMBALANCE_RATIO:
            limitations.append(
                "The validation split has fewer than one minority row for every five "
                "majority rows. The isotonic map can place a step on those minority rows. "
                "This note is not a comparison with Platt scaling."
            )
    medians = {
        name: float(value)
        for name, value in zip(kept, pipeline.named_steps["imputer"].statistics_, strict=True)
    }
    coefficients = {
        name: float(value)
        for name, value in zip(kept, pipeline.named_steps["model"].coef_.ravel(), strict=True)
    }
    metrics = {
        "split": "test",
        "classification_calibrated_threshold": classification_report(y_labels, predicted),
        "classification_uncalibrated_threshold": classification_report(y_labels, base_predicted),
        "calibration": calibration_report(
            y_test, test_calibrated[:, 1], raw_malicious, calibration
        ),
        "n_train": int(len(train)),
        "n_validation": int(len(validation)),
        "n_test": int(len(test)),
    }
    metadata = {
        "artifact_schema_version": ARTIFACT_SCHEMA_VERSION,
        "model_name": model_name,
        "algorithm": "logistic_regression",
        "calibration_method": calibration,
        "calibration_min_rows": MIN_ISOTONIC_ROWS if calibration == "isotonic" else None,
        "calibration_min_per_class": MIN_ISOTONIC_PER_CLASS if calibration == "isotonic" else None,
        "dataset_id": dataset_id,
        "dataset_version": dataset_version,
        "feature_names": kept,
        "feature_order": "known_cicflowmeter_then_caller",
        "dropped_constant_features": dropped_constant,
        "preprocessing_fit_split": "train",
        "calibration_fit_split": "validation",
        "evaluation_split": "test",
        "preprocessing_rows": int(len(train)),
        "calibration_rows": int(calibrator.n_rows_),
        "validation_class_counts": validation_counts,
        "train_class_counts": {
            BENIGN_LABEL: int((y_train == 0).sum()),
            MALICIOUS_LABEL: int((y_train == 1).sum()),
        },
        "feature_medians": medians,
        "coefficients": coefficients,
        "class_labels": {"0": BENIGN_LABEL, "1": MALICIOUS_LABEL},
        "positive_class": MALICIOUS_LABEL,
        "seed": seed,
        "split_strategy": split_strategy,
        "class_weight": "balanced",
        "limitations": [
            *limitations,
            "The baseline is a class-weighted logistic regression on single-flow features.",
            "Raw predict_proba values are not reported as calibrated probabilities.",
            "Platt scaling (sigmoid) or isotonic regression is fit on the validation split only.",
            "No hyperparameter search was run, so the test split was not used for model selection.",
            "Destination port can stand in for services that CICIDS2017 attacks happen to use.",
        ],
    }
    return TrainedBaseline(
        pipeline=pipeline, calibrator=calibrator, metadata=metadata, metrics=metrics
    )


def _imputer_kwargs() -> dict:
    kwargs: dict = {"strategy": "median"}
    if "keep_empty_features" in inspect.signature(SimpleImputer).parameters:
        kwargs["keep_empty_features"] = True
    return kwargs


def _ordered_features(candidates: list[str]) -> list[str]:
    blocked = sorted(name for name in candidates if is_blocked_model_feature(name))
    if blocked:
        raise DatasetValidationError(
            "Refusing to train with identifier or label columns in the feature list: "
            + ", ".join(blocked)
            + "."
        )
    known = [name for name in KNOWN_NUMERIC_FEATURES if name in set(candidates)]
    extra = [name for name in candidates if name not in set(known)]
    return known + extra


def _assert_fit_on_train(pipeline: Pipeline, n_train: int) -> None:
    """The scaler records how many rows it saw. The imputer in this sklearn does not."""
    scaler_rows = int(pipeline.named_steps["scaler"].n_samples_seen_)
    if scaler_rows != n_train:
        raise DatasetValidationError("Preprocessing was not fit on the training split alone.")
    imputer = pipeline.named_steps["imputer"]
    model = pipeline.named_steps["model"]
    if len(imputer.statistics_) != model.n_features_in_:
        raise DatasetValidationError("The imputer and the classifier do not share a feature axis.")
    if model.class_weight != "balanced":
        raise DatasetValidationError("The logistic baseline must use class_weight='balanced'.")


def _informative_features(
    train: pd.DataFrame, candidates: list[str]
) -> tuple[list[str], list[str]]:
    kept: list[str] = []
    dropped: list[str] = []
    for name in candidates:
        unique = train[name].nunique(dropna=True)
        if unique <= 1:
            dropped.append(name)
        else:
            kept.append(name)
    if not kept:
        raise DatasetValidationError("No feature varies inside the training split.")
    return kept, dropped


def _binary(labels: pd.Series) -> np.ndarray:
    return (labels.to_numpy() == MALICIOUS_LABEL).astype(int)
