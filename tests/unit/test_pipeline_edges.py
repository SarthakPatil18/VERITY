"""Ingestion, leakage, artifact, and metric edges.

Frames here are synthetic. Nothing in this module is a CICIDS2017 result.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.exceptions import (
    CalibrationError,
    DatasetValidationError,
    ModelNotReadyError,
    PredictionInputError,
)
from app.data.columns import normalize_label
from app.data.pipeline import prepare_cicids2017
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.models.artifacts.store import load_artifact, save_artifact
from app.models.baseline.train import train_baseline
from app.models.prediction.service import PredictionService
from tests.fixtures.edge_cases import (
    write_empty_csv,
    write_faulty_flow_csv,
    write_header_only_csv,
)


def test_faulty_csv_is_normalized_without_leaking_identifiers(tmp_path: Path) -> None:
    prepared = prepare_cicids2017(
        write_faulty_flow_csv(tmp_path / "faults.csv"),
        seed=42,
        train_fraction=0.7,
        validation_fraction=0.15,
        max_bytes=1_000_000,
    )
    frame = prepared.frame
    assert "operator_note" not in frame.columns
    assert "flow_duration__dup1" not in frame.columns
    assert list(frame.columns).count("flow_duration") == 1
    assert "cwe_flag_count" in frame.columns
    assert "cwr_flag_count" not in frame.columns
    first = frame.loc[frame["source_ip"] == "10.0.0.0"].iloc[0]
    assert first["flow_duration"] == pytest.approx(10.0)
    assert first["cwe_flag_count"] == pytest.approx(0.0)
    cleaning = prepared.metadata["cleaning"]
    assert cleaning["corrupt_rows_skipped"] == 1
    assert cleaning["non_numeric_values_coerced"] >= 1
    assert cleaning["infinite_values_replaced"] >= 1
    assert cleaning["dropped_missing_label"] >= 1
    assert cleaning["blank_rows"] >= 1
    features = set(prepared.metadata["numeric_features"])
    assert "source_ip" not in features
    assert "label_binary" not in features
    assert "label_original" not in features
    assert "operator_note" in prepared.metadata["unknown_columns"]
    groups = {
        name: set(frame.loc[frame["split"] == name, "group_id"])
        for name in ("train", "validation", "test")
    }
    assert groups["train"].isdisjoint(groups["validation"])
    assert groups["train"].isdisjoint(groups["test"])
    assert groups["validation"].isdisjoint(groups["test"])
    assert prepared.metadata["limitations"]


def test_empty_and_header_only_csvs_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(DatasetValidationError, match="empty"):
        prepare_cicids2017(
            write_empty_csv(tmp_path / "empty.csv"),
            seed=1,
            train_fraction=0.7,
            validation_fraction=0.15,
            max_bytes=1_000_000,
        )
    with pytest.raises(DatasetValidationError, match="no data rows"):
        prepare_cicids2017(
            write_header_only_csv(tmp_path / "header.csv"),
            seed=1,
            train_fraction=0.7,
            validation_fraction=0.15,
            max_bytes=1_000_000,
        )


def test_nbsp_benign_is_the_negative_class() -> None:
    assert normalize_label("benign\u00a0")[0] == "BENIGN"
    assert normalize_label("benign\u00a0")[2] is False


def test_identifiers_and_labels_cannot_be_trained() -> None:
    frame = _frame()
    frame["source_ip"] = "10.0.0.1"
    frame["label_original"] = frame["label_binary"]
    with pytest.raises(DatasetValidationError, match="identifier or label"):
        _train(frame, ["signal", "source_ip"])
    with pytest.raises(DatasetValidationError, match="identifier or label"):
        _train(frame, ["signal", "label_original"])


def test_known_features_keep_a_stable_order_and_train_only_selection() -> None:
    frame = _frame()
    frame["destination_port"] = np.where(frame["label_binary"] == "MALICIOUS", 80, 443)
    frame["protocol"] = np.where(frame["label_binary"] == "MALICIOUS", 6, 17)
    frame["flow_duration"] = np.where(frame["label_binary"] == "MALICIOUS", 10.0, 50.0)
    frame["constant_on_train"] = 1.0
    frame.loc[frame["split"] != "train", "constant_on_train"] = frame.loc[
        frame["split"] != "train", "signal"
    ]
    trained = _train(
        frame,
        ["flow_duration", "destination_port", "protocol", "signal", "constant_on_train"],
    )
    assert trained.metadata["feature_names"] == [
        "destination_port",
        "protocol",
        "flow_duration",
        "signal",
    ]
    assert "constant_on_train" in trained.metadata["dropped_constant_features"]
    assert "constant_on_train" not in trained.metadata["feature_names"]
    assert list(trained.pipeline.feature_names_in_) == trained.metadata["feature_names"]


def test_preprocessing_and_calibration_ignore_the_test_split() -> None:
    frame = _frame()
    frame["signal"] = np.where(frame["split"] == "test", 1000.0, frame["signal"])
    trained = _train(frame, ["signal", "noise"])
    assert int(trained.pipeline.named_steps["scaler"].n_samples_seen_) == trained.metrics["n_train"]
    assert len(trained.pipeline.named_steps["imputer"].statistics_) == len(
        trained.metadata["feature_names"]
    )
    assert trained.metadata["calibration_rows"] == trained.metrics["n_validation"]
    assert trained.metadata["preprocessing_fit_split"] == "train"
    assert trained.metadata["calibration_fit_split"] == "validation"
    assert trained.pipeline.named_steps["model"].class_weight == "balanced"
    signal_index = trained.metadata["feature_names"].index("signal")
    train_mean = float(frame.loc[frame["split"] == "train", "signal"].mean())
    assert trained.pipeline.named_steps["scaler"].mean_[signal_index] == pytest.approx(train_mean)
    mutated = frame.copy()
    mutated.loc[mutated["split"] == "test", "label_binary"] = "BENIGN"
    again = _train(mutated, ["signal", "noise"])
    repeated = _train(frame, ["signal", "noise"])
    for name, value in trained.metadata["coefficients"].items():
        assert again.metadata["coefficients"][name] == pytest.approx(value)
        assert repeated.metadata["coefficients"][name] == pytest.approx(value)
    assert again.metadata["seed"] == trained.metadata["seed"]


def test_prediction_rejects_bad_features_and_keeps_scores_separate() -> None:
    trained = _train(_frame(), ["signal", "noise"])
    artifact = {
        "pipeline": trained.pipeline,
        "calibrator": trained.calibrator,
        "metadata": trained.metadata,
    }
    service = PredictionService(artifact)
    clean = service.predict({"signal": 6.0, "noise": 0.2})
    with_extras = service.predict(
        {
            "signal": 6.0,
            "noise": 0.2,
            "source_ip": "10.9.9.9",
            "label_original": "BENIGN",
            "not_a_feature": 1.0,
        }
    )
    assert with_extras.raw_scores == clean.raw_scores
    assert with_extras.calibrated_confidence == clean.calibrated_confidence
    missing = service.predict({"signal": None, "noise": 0.2})
    infinite = service.predict({"signal": float("inf"), "noise": 0.2})
    assert missing.raw_scores == infinite.raw_scores
    with pytest.raises(PredictionInputError, match="missing features"):
        service.predict({"noise": 0.2})
    with pytest.raises(PredictionInputError, match="not numeric"):
        service.predict({"signal": "fast", "noise": 0.2})

    class Shift:
        def predict_proba(self, scores: np.ndarray) -> np.ndarray:
            count = len(np.asarray(scores).reshape(-1))
            return np.column_stack([np.full(count, 0.25), np.full(count, 0.75)])

    shifted = PredictionService({**artifact, "calibrator": Shift()})
    result = shifted.predict({"signal": 6.0, "noise": 0.2})
    assert result.calibrated_probabilities is not None
    assert result.calibrated_probabilities["MALICIOUS"] == pytest.approx(0.75)
    assert result.calibrated_confidence == pytest.approx(0.75)
    assert result.raw_scores["MALICIOUS"] != pytest.approx(0.75)
    assert result.predicted_label == "MALICIOUS"


def test_artifact_hash_and_feature_list_are_checked(tmp_path: Path) -> None:
    trained = _train(_frame(), ["signal", "noise"])
    path = tmp_path / "models" / "model.joblib"
    payload = {
        "pipeline": trained.pipeline,
        "calibrator": trained.calibrator,
        "metadata": trained.metadata,
    }
    digest = save_artifact(path, payload)
    loaded = load_artifact(path, tmp_path, expected_sha256=digest)
    assert loaded["metadata"]["feature_names"] == trained.metadata["feature_names"]
    original = path.read_bytes()
    path.write_bytes(original[:-1] + bytes([original[-1] ^ 0x01]))
    with pytest.raises(ModelNotReadyError, match="hash"):
        load_artifact(path, tmp_path, expected_sha256=digest)
    path.write_bytes(original)
    broken = {
        "pipeline": trained.pipeline,
        "calibrator": trained.calibrator,
        "metadata": {**trained.metadata, "feature_names": ["source_ip"]},
    }
    broken_path = tmp_path / "models" / "broken.joblib"
    save_artifact(broken_path, broken)
    with pytest.raises(ModelNotReadyError, match="identifier or label"):
        load_artifact(broken_path, tmp_path)
    uncalibrated = {
        "pipeline": trained.pipeline,
        "calibrator": None,
        "metadata": trained.metadata,
    }
    bare_path = tmp_path / "models" / "bare.joblib"
    save_artifact(bare_path, uncalibrated)
    with pytest.raises(ModelNotReadyError, match="calibrator"):
        load_artifact(bare_path, tmp_path)


def test_calibrator_rejects_non_finite_scores() -> None:
    from app.models.calibration.calibrator import ProbabilityCalibrator

    calibrator = ProbabilityCalibrator("sigmoid", seed=1)
    with pytest.raises(CalibrationError, match="finite"):
        calibrator.fit(np.array([0.1, np.inf]), np.array([0, 1]))
    with pytest.raises(CalibrationError, match="lengths"):
        calibrator.fit(np.array([0.1, 0.2]), np.array([0, 1, 1]))


def test_metric_report_covers_per_class_and_calibration_diagnostics() -> None:
    report = classification_report(
        np.array(["BENIGN", "MALICIOUS", "BENIGN", "MALICIOUS"]),
        np.array(["MALICIOUS", "MALICIOUS", "BENIGN", "BENIGN"]),
    )
    assert report["confusion_matrix_labels"] == ["BENIGN", "MALICIOUS"]
    assert report["per_class"]["BENIGN"]["support"] == 2
    assert report["per_class"]["MALICIOUS"]["recall"] == pytest.approx(0.5)
    assert set(report["per_class"]["BENIGN"]) == {"precision", "recall", "f1", "support"}
    assert report["false_positive_rate"] == pytest.approx(0.5)
    assert report["macro_f1"] >= 0.0
    none_benign = classification_report(
        np.array(["MALICIOUS", "MALICIOUS"]),
        np.array(["MALICIOUS", "MALICIOUS"]),
    )
    assert none_benign["false_positive_rate"] is None
    with pytest.raises(ValueError, match="lengths"):
        classification_report(np.array(["BENIGN"]), np.array(["BENIGN", "MALICIOUS"]))
    calibration = calibration_report(
        np.array([0, 1, 1, 0]),
        np.array([0.1, 0.8, 0.9, 0.2]),
        np.array([0.4, 0.7, 0.6, 0.3]),
        "sigmoid",
    )
    assert 0.0 <= calibration["brier_score_calibrated"] <= 1.0
    assert 0.0 <= calibration["brier_score_uncalibrated"] <= 1.0
    assert 0.0 <= calibration["expected_calibration_error"] <= 1.0
    assert calibration["reliability_bins"]
    assert "not a calibrated" in calibration["note"]
    with pytest.raises(ValueError, match="lengths"):
        calibration_report(np.array([0, 1]), np.array([0.2]), np.array([0.2, 0.8]), "sigmoid")


def _frame() -> pd.DataFrame:
    rows = []
    groups = {0: "train", 1: "validation", 2: "test"}
    for index in range(90):
        label = "MALICIOUS" if index % 2 else "BENIGN"
        rows.append(
            {
                "split": groups[index % 3],
                "label_binary": label,
                "signal": 6.0 if label == "MALICIOUS" else 0.0,
                "noise": float(index % 5),
            }
        )
    return pd.DataFrame(rows)


def _train(frame: pd.DataFrame, features: list[str]):
    return train_baseline(
        frame,
        candidate_features=features,
        dataset_id="d",
        dataset_version="v",
        split_strategy="row",
        limitations=["synthetic fixture, not a CICIDS2017 result"],
        seed=7,
    )
