"""Preprocessing, splitting, calibration, and prediction."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.exceptions import CalibrationError, DatasetValidationError
from app.data.pipeline import prepare_cicids2017
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.models.baseline.train import train_baseline
from app.models.calibration.calibrator import ProbabilityCalibrator
from app.models.prediction.service import PredictionService
from tests.fixtures.synthetic import write_synthetic_cicids


def test_prepare_is_reproducible_and_does_not_leak_groups(tmp_path: Path) -> None:
    csv_path = write_synthetic_cicids(tmp_path / "sample.csv")
    first = prepare_cicids2017(
        csv_path, seed=42, train_fraction=0.7, validation_fraction=0.15, max_bytes=10_000_000
    )
    second = prepare_cicids2017(
        csv_path, seed=42, train_fraction=0.7, validation_fraction=0.15, max_bytes=10_000_000
    )
    assert first.content_hash == second.content_hash
    assert first.metadata["split"]["split_strategy"] == "source_ip_group"
    train_groups = set(first.frame.loc[first.frame["split"] == "train", "group_id"])
    test_groups = set(first.frame.loc[first.frame["split"] == "test", "group_id"])
    assert train_groups.isdisjoint(test_groups)
    assert "label" not in first.frame.columns
    assert "label_binary" in first.frame.columns
    assert first.metadata["cleaning"]["dropped_duplicates"] >= 1
    assert first.metadata["cleaning"]["dropped_missing_label"] >= 1
    assert first.metadata["cleaning"]["infinite_values_replaced"] >= 1
    assert "Web Attack" in " ".join(first.metadata["original_label_counts"])
    features = set(first.metadata["numeric_features"])
    assert "source_ip" not in features
    assert "label_binary" not in features


def test_missing_label_column_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("Destination Port,Flow Duration\n80,10\n", encoding="utf-8")
    with pytest.raises(DatasetValidationError):
        prepare_cicids2017(
            path, seed=1, train_fraction=0.7, validation_fraction=0.15, max_bytes=10_000_000
        )


def test_imputer_median_comes_from_training_rows_only() -> None:
    rows = []
    for index in range(30):
        rows.append(
            {
                "split": "train",
                "label_binary": "MALICIOUS" if index % 2 else "BENIGN",
                "signal": 5.0 if index % 2 else 0.0,
                "heldout_only": float(index % 2),
            }
        )
    for index in range(9):
        split = "validation" if index < 6 else "test"
        rows.append(
            {
                "split": split,
                "label_binary": "MALICIOUS" if index % 2 else "BENIGN",
                "signal": 5.0 if index % 2 else 0.0,
                "heldout_only": 100.0,
            }
        )
    frame = pd.DataFrame(rows)
    trained = train_baseline(
        frame,
        candidate_features=["signal", "heldout_only"],
        dataset_id="d",
        dataset_version="v",
        split_strategy="test",
        limitations=[],
        seed=1,
    )
    assert trained.metadata["feature_medians"]["heldout_only"] == pytest.approx(0.5)
    assert "label_binary" not in trained.metadata["feature_names"]


def test_prediction_keeps_raw_and_calibrated_scores_separate() -> None:
    rng = np.random.default_rng(0)
    rows = []
    groups = {0: "train", 1: "validation", 2: "test"}
    for index in range(90):
        label = "MALICIOUS" if index % 2 else "BENIGN"
        rows.append(
            {
                "split": groups[index % 3],
                "label_binary": label,
                "signal": (6.0 if label == "MALICIOUS" else 0.0) + float(rng.normal(0, 0.05)),
                "noise": float(rng.normal(0, 1)),
            }
        )
    frame = pd.DataFrame(rows)
    trained = train_baseline(
        frame,
        candidate_features=["signal", "noise"],
        dataset_id="d",
        dataset_version="v",
        split_strategy="row",
        limitations=[],
        seed=0,
    )
    artifact = {
        "pipeline": trained.pipeline,
        "calibrator": trained.calibrator,
        "metadata": trained.metadata,
    }
    result = PredictionService(artifact).predict(
        {"signal": 6.0, "noise": 0.2, "source_ip": "ignored"}
    )
    assert result.is_calibrated is True
    assert result.calibrated_confidence is not None
    assert (
        result.raw_scores["MALICIOUS"] != result.calibrated_confidence
        or result.predicted_label == "MALICIOUS"
    )
    assert result.calibrated_probabilities is not None
    assert sum(result.calibrated_probabilities.values()) == pytest.approx(1.0, abs=1e-6)
    bare = {"pipeline": trained.pipeline, "calibrator": None, "metadata": trained.metadata}
    uncalibrated = PredictionService(bare).predict({"signal": 6.0, "noise": 0.2})
    assert uncalibrated.is_calibrated is False
    assert uncalibrated.calibrated_confidence is None
    assert "MALICIOUS" in uncalibrated.raw_scores


def test_platt_requires_two_classes() -> None:
    calibrator = ProbabilityCalibrator("sigmoid")
    with pytest.raises(CalibrationError):
        calibrator.fit(np.array([0.1, 0.2]), np.array([0, 0]))


def test_metric_helpers_are_computed() -> None:
    report = classification_report(
        np.array(["BENIGN", "MALICIOUS", "BENIGN"]),
        np.array(["MALICIOUS", "MALICIOUS", "BENIGN"]),
    )
    assert report["false_positive_rate"] == pytest.approx(0.5)
    assert report["false_negative_rate"] == pytest.approx(0.0)
    assert report["support"]["BENIGN"] == 2
    calibration = calibration_report(
        np.array([0, 1, 1]), np.array([0.2, 0.8, 0.9]), np.array([0.4, 0.6, 0.7]), "sigmoid"
    )
    assert 0.0 <= calibration["brier_score_calibrated"] <= 1.0
    assert calibration["roc_auc_calibrated"] == pytest.approx(1.0)
    assert calibration["pr_auc_calibrated"] == pytest.approx(1.0)
    assert "not a calibrated" in calibration["note"]
    single_class = calibration_report(
        np.array([1, 1]), np.array([0.8, 0.9]), np.array([0.6, 0.7]), "sigmoid"
    )
    assert single_class["roc_auc_calibrated"] is None
    assert single_class["pr_auc_calibrated"] is None
