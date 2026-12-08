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

from app.core.constants import ARTIFACT_SCHEMA_VERSION, BENIGN_LABEL, MALICIOUS_LABEL
from app.core.exceptions import CalibrationError, DatasetValidationError
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.models.calibration.calibrator import ProbabilityCalibrator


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
    required = {"split", "label_binary", *candidate_features}
    missing = required - set(frame.columns)
    if missing:
        raise DatasetValidationError(
            "Prepared frame is missing columns: " + ", ".join(sorted(missing))
        )
    forbidden = {"label_binary", "label_original", "label"} & set(candidate_features)
    if forbidden:
        raise DatasetValidationError("Refusing to train with label columns in the feature list.")

    train = frame.loc[frame["split"] == "train"]
    validation = frame.loc[frame["split"] == "validation"]
    test = frame.loc[frame["split"] == "test"]
    if train.empty or validation.empty or test.empty:
        raise DatasetValidationError("Train, validation, and test splits must all be non-empty.")

    kept, dropped_constant = _informative_features(train, candidate_features)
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
    validation_scores = pipeline.decision_function(validation[kept])
    calibrator = ProbabilityCalibrator(calibration).fit(validation_scores, y_validation)

    test_raw = pipeline.predict_proba(test[kept])
    test_scores = pipeline.decision_function(test[kept])
    test_calibrated = calibrator.predict_proba(test_scores)
    classes = [int(item) for item in pipeline.named_steps["model"].classes_]
    raw_malicious = test_raw[:, classes.index(1)]
    predicted = np.where(test_calibrated[:, 1] >= 0.5, MALICIOUS_LABEL, BENIGN_LABEL)
    base_predicted = np.where(raw_malicious >= 0.5, MALICIOUS_LABEL, BENIGN_LABEL)
    y_labels = np.where(y_test == 1, MALICIOUS_LABEL, BENIGN_LABEL)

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
        "dataset_id": dataset_id,
        "dataset_version": dataset_version,
        "feature_names": kept,
        "dropped_constant_features": dropped_constant,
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
