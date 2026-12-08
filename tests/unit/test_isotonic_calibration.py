"""Isotonic calibration on synthetic frames. These checks are not a CICIDS2017 result.

Nothing here ranks isotonic regression against Platt scaling.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.exceptions import CalibrationError, ModelNotReadyError
from app.models.artifacts.store import load_artifact, save_artifact
from app.models.baseline.train import train_baseline
from app.models.calibration.calibrator import (
    MIN_ISOTONIC_PER_CLASS,
    MIN_ISOTONIC_ROWS,
    ProbabilityCalibrator,
)
from app.models.prediction.service import PredictionService


def _frame(
    *,
    n_train: int = 40,
    n_validation: int = 24,
    n_test: int = 20,
    validation_malicious: int | None = None,
    seed: int = 3,
) -> pd.DataFrame:
    if validation_malicious is None:
        validation_malicious = n_validation // 2
    rng = np.random.default_rng(seed)
    rows: list[dict] = []

    def add(split: str, count: int, malicious: int) -> None:
        for index in range(count):
            label = "MALICIOUS" if index < malicious else "BENIGN"
            signal = (4.0 if label == "MALICIOUS" else 0.0) + float(rng.normal(0, 0.15))
            rows.append(
                {
                    "split": split,
                    "label_binary": label,
                    "signal": signal,
                    "noise": float(rng.normal(0, 1)),
                }
            )

    add("train", n_train, n_train // 2)
    add("validation", n_validation, validation_malicious)
    add("test", n_test, n_test // 2)
    return pd.DataFrame(rows)


def _train(frame: pd.DataFrame, method: str, seed: int = 7):
    return train_baseline(
        frame,
        candidate_features=["signal", "noise"],
        dataset_id="synthetic",
        dataset_version="v",
        split_strategy="row",
        limitations=["synthetic fixture, not a CICIDS2017 result"],
        seed=seed,
        calibration=method,
    )


def test_isotonic_fit_uses_validation_rows_and_records_the_method() -> None:
    frame = _frame()
    trained = _train(frame, "isotonic")
    validation = frame.loc[frame["split"] == "validation"]
    assert trained.metadata["calibration_method"] == "isotonic"
    assert trained.metadata["calibration_fit_split"] == "validation"
    assert trained.metadata["calibration_rows"] == len(validation)
    assert trained.calibrator.n_rows_ == len(validation)
    assert trained.calibrator.class_counts_ == {
        0: int((validation["label_binary"] == "BENIGN").sum()),
        1: int((validation["label_binary"] == "MALICIOUS").sum()),
    }
    assert trained.metadata["calibration_min_rows"] == MIN_ISOTONIC_ROWS
    assert trained.metadata["calibration_min_per_class"] == MIN_ISOTONIC_PER_CLASS
    assert trained.metadata["validation_class_counts"]["BENIGN"] == 12
    assert trained.metadata["validation_class_counts"]["MALICIOUS"] == 12
    assert "not reported as calibrated probabilities" in " ".join(trained.metadata["limitations"])
    scores = trained.pipeline.decision_function(validation[trained.metadata["feature_names"]])
    probabilities = trained.calibrator.predict_proba(scores)
    assert probabilities.shape == (len(validation), 2)
    assert np.all(probabilities >= 0.0)
    assert np.all(probabilities <= 1.0)
    assert probabilities.sum(axis=1) == pytest.approx(1.0)


def test_isotonic_refuses_too_few_validation_rows_and_platt_still_fits() -> None:
    frame = _frame(n_validation=12, validation_malicious=6)
    with pytest.raises(CalibrationError, match="at least 20 validation rows"):
        _train(frame, "isotonic")
    platt = _train(frame, "sigmoid")
    assert platt.metadata["calibration_method"] == "sigmoid"
    assert platt.metadata["calibration_min_rows"] is None
    assert platt.calibrator.n_rows_ == 12


def test_isotonic_refuses_a_single_validation_class() -> None:
    frame = _frame(validation_malicious=0)
    with pytest.raises(CalibrationError, match="one class"):
        _train(frame, "isotonic")
    scores = np.linspace(-1.0, 1.0, MIN_ISOTONIC_ROWS)
    labels = np.zeros(MIN_ISOTONIC_ROWS, dtype=int)
    with pytest.raises(CalibrationError, match="one class"):
        ProbabilityCalibrator("isotonic", seed=1).fit(scores, labels)


def test_imbalanced_validation_stays_inside_probability_bounds() -> None:
    frame = _frame(n_validation=40, validation_malicious=MIN_ISOTONIC_PER_CLASS)
    trained = _train(frame, "isotonic")
    counts = trained.metadata["validation_class_counts"]
    assert counts["MALICIOUS"] == MIN_ISOTONIC_PER_CLASS
    assert counts["MALICIOUS"] / counts["BENIGN"] < 0.2
    note = " ".join(trained.metadata["limitations"])
    assert "not a comparison with Platt scaling" in note
    grid = np.linspace(-8.0, 8.0, 17)
    probabilities = trained.calibrator.predict_proba(grid)
    assert np.all(probabilities >= 0.0)
    assert np.all(probabilities <= 1.0)
    assert np.all(np.diff(probabilities[:, 1]) >= -1e-12)
    balanced = _train(_frame(), "isotonic")
    assert not any("every five" in item for item in balanced.metadata["limitations"])


def test_isotonic_rejects_non_finite_scores_and_illegal_labels() -> None:
    scores = np.linspace(-1.0, 1.0, MIN_ISOTONIC_ROWS)
    labels = np.array([0, 1] * (MIN_ISOTONIC_ROWS // 2))
    calibrator = ProbabilityCalibrator("isotonic", seed=1)
    with pytest.raises(CalibrationError, match="finite"):
        calibrator.fit(np.concatenate([scores[:1], [np.inf]]), labels[:2])
    with pytest.raises(CalibrationError, match="0 or 1"):
        calibrator.fit(scores, np.full(MIN_ISOTONIC_ROWS, 2))
    with pytest.raises(CalibrationError, match="no validation rows"):
        calibrator.fit(np.array([]), np.array([]))
    fitted = calibrator.fit(scores, labels)
    with pytest.raises(CalibrationError, match="finite"):
        fitted.predict_proba(np.array([0.0, np.nan]))


def test_saved_isotonic_artifact_reloads_the_same_probabilities(tmp_path: Path) -> None:
    trained = _train(_frame(), "isotonic", seed=11)
    path = tmp_path / "models" / "isotonic.joblib"
    digest = save_artifact(
        path,
        {
            "pipeline": trained.pipeline,
            "calibrator": trained.calibrator,
            "metadata": trained.metadata,
        },
    )
    loaded = load_artifact(path, tmp_path, expected_sha256=digest)
    assert loaded["metadata"]["calibration_method"] == "isotonic"
    assert loaded["calibrator"].method == "isotonic"
    grid = np.linspace(-2.0, 2.0, 9)
    assert loaded["calibrator"].predict_proba(grid) == pytest.approx(
        trained.calibrator.predict_proba(grid)
    )
    mismatched = {
        "pipeline": trained.pipeline,
        "calibrator": trained.calibrator,
        "metadata": {**trained.metadata, "calibration_method": "sigmoid"},
    }
    mismatched_path = tmp_path / "models" / "mismatched.joblib"
    save_artifact(mismatched_path, mismatched)
    with pytest.raises(ModelNotReadyError, match="does not match"):
        load_artifact(mismatched_path, tmp_path)
    unfitted = ProbabilityCalibrator("isotonic", seed=11)
    bare = {
        "pipeline": trained.pipeline,
        "calibrator": unfitted,
        "metadata": trained.metadata,
    }
    bare_path = tmp_path / "models" / "unfitted.joblib"
    save_artifact(bare_path, bare)
    with pytest.raises(ModelNotReadyError, match="not fit"):
        load_artifact(bare_path, tmp_path)


def test_repeated_isotonic_training_matches_and_ignores_the_test_split() -> None:
    frame = _frame(seed=5)
    first = _train(frame, "isotonic", seed=9)
    second = _train(frame, "isotonic", seed=9)
    grid = np.linspace(-3.0, 3.0, 13)
    assert first.calibrator.predict_proba(grid) == pytest.approx(
        second.calibrator.predict_proba(grid)
    )
    assert first.metadata["coefficients"] == pytest.approx(second.metadata["coefficients"])

    mutated = frame.copy()
    test = mutated["split"] == "test"
    mutated.loc[test, "signal"] = 1_000.0
    mutated.loc[test, "label_binary"] = "BENIGN"
    retrained = _train(mutated, "isotonic", seed=9)
    assert retrained.calibrator.n_rows_ == int((frame["split"] == "validation").sum())
    assert retrained.calibrator.n_rows_ != len(frame)
    assert retrained.calibrator.predict_proba(grid) == pytest.approx(
        first.calibrator.predict_proba(grid)
    )
    assert retrained.metadata["coefficients"] == pytest.approx(first.metadata["coefficients"])
    assert retrained.metadata["preprocessing_rows"] == int((frame["split"] == "train").sum())


def test_isotonic_and_platt_keep_raw_scores_separate_on_the_same_split() -> None:
    frame = _frame(seed=8)
    isotonic = _train(frame, "isotonic", seed=4)
    platt = _train(frame, "sigmoid", seed=4)
    assert isotonic.metadata["coefficients"] == pytest.approx(platt.metadata["coefficients"])
    assert isotonic.metadata["calibration_rows"] == platt.metadata["calibration_rows"]
    for trained in (isotonic, platt):
        report = trained.metrics["calibration"]
        assert 0.0 <= report["brier_score_calibrated"] <= 1.0
        assert 0.0 <= report["brier_score_uncalibrated"] <= 1.0
        assert "not a calibrated probability" in report["note"]
        artifact = {
            "pipeline": trained.pipeline,
            "calibrator": trained.calibrator,
            "metadata": trained.metadata,
        }
        result = PredictionService(artifact).predict({"signal": 4.0, "noise": 0.1})
        row = pd.DataFrame([{"signal": 4.0, "noise": 0.1}])
        names = trained.metadata["feature_names"]
        direct = trained.pipeline.predict_proba(row[names])[0]
        classes = [int(item) for item in trained.pipeline.named_steps["model"].classes_]
        assert result.raw_scores["MALICIOUS"] == pytest.approx(direct[classes.index(1)])
        score = trained.pipeline.decision_function(row[names])
        calibrated = trained.calibrator.predict_proba(score)[0]
        assert result.calibrated_probabilities is not None
        assert result.calibrated_probabilities["MALICIOUS"] == pytest.approx(calibrated[1])
        assert result.is_calibrated is True
        assert result.calibrated_confidence == pytest.approx(
            result.calibrated_probabilities[result.predicted_label]
        )
