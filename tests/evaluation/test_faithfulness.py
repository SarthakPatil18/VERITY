"""The fidelity gap must follow the documented formula and move in the expected direction."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.core.constants import FIDELITY_GAP_FORMULA
from app.evaluation.faithfulness import evaluate_fidelity, feature_perturbation, fidelity_gap
from app.models.baseline.train import train_baseline
from app.models.prediction.service import PredictionService


def test_formula_matches_the_documented_definition() -> None:
    gap = fidelity_gap([0.4, 0.6], [0.1, 0.1])
    assert gap == np.float64(-0.4) or gap == -0.4
    assert "FG = CFI - IFI" in FIDELITY_GAP_FORMULA


def _trained() -> tuple[PredictionService, dict]:
    rows = []
    splits = {0: "train", 1: "validation", 2: "test"}
    rng = np.random.default_rng(1)
    for index in range(120):
        label = "MALICIOUS" if index % 2 else "BENIGN"
        rows.append(
            {
                "split": splits[index % 3],
                "label_binary": label,
                "signal": (8.0 if label == "MALICIOUS" else 0.0) + float(rng.normal(0, 0.01)),
                "noise": float(rng.normal(0, 1)),
            }
        )
    trained = train_baseline(
        pd.DataFrame(rows),
        candidate_features=["signal", "noise"],
        dataset_id="d",
        dataset_version="v",
        split_strategy="row",
        limitations=[],
        seed=1,
    )
    predictor = PredictionService(
        {
            "pipeline": trained.pipeline,
            "calibrator": trained.calibrator,
            "metadata": trained.metadata,
        }
    )
    return predictor, {"signal": 8.0, "noise": 3.0}


def test_cited_signal_is_more_influential_than_noise() -> None:
    predictor, features = _trained()
    faithful = evaluate_fidelity(predictor, features, ["signal"])
    unfaithful = evaluate_fidelity(predictor, features, ["noise"])
    assert faithful["defined"] is True
    assert unfaithful["defined"] is True
    assert faithful["fidelity_gap"] < 0
    assert faithful["fidelity_gap"] < unfaithful["fidelity_gap"]
    again = evaluate_fidelity(predictor, features, ["signal"])
    assert again["fidelity_gap"] == faithful["fidelity_gap"]
    assert faithful["limitations"]


def test_gap_matches_control_minus_influential_impact() -> None:
    predictor, features = _trained()
    report = evaluate_fidelity(predictor, features, ["signal"])
    assert report["defined"] is True
    assert report["formula"] == FIDELITY_GAP_FORMULA
    expected = fidelity_gap(
        [report["deltas"]["signal"]],
        [report["deltas"][name] for name in report["control_features"]],
    )
    assert report["fidelity_gap"] == expected
    assert report["fidelity_gap"] == (
        report["control_feature_impact"] - report["influential_feature_impact"]
    )


def test_removal_addition_and_irrelevant_perturbations() -> None:
    predictor, features = _trained()
    removed_signal = feature_perturbation(predictor, features, "signal", mode="removal")
    removed_noise = feature_perturbation(predictor, features, "noise", mode="removal")
    assert removed_signal["supported"] is True
    assert removed_noise["supported"] is True
    assert removed_signal["delta"] > removed_noise["delta"]

    medians = predictor.metadata["feature_medians"]
    at_median = {"signal": float(medians["signal"]), "noise": float(medians["noise"])}
    added = feature_perturbation(
        predictor, at_median, "signal", mode="addition", addition_value=8.0
    )
    assert added["supported"] is True
    assert added["delta"] > 0
    unknown = feature_perturbation(
        predictor, features, "not_a_feature", mode="addition", addition_value=8.0
    )
    assert unknown["supported"] is False
    assert unknown["reason"] == "feature_not_in_model"
    assert unknown["delta"] == 0.0
    missing_value = feature_perturbation(predictor, features, "signal", mode="addition")
    assert missing_value["supported"] is False
    assert missing_value["reason"] == "addition_value_required"

    irrelevant = feature_perturbation(predictor, features, "noise", mode="removal")
    assert irrelevant["delta"] < removed_signal["delta"]
    ignored = feature_perturbation(predictor, features, "not_a_feature", mode="removal")
    assert ignored["supported"] is False
    assert ignored["delta"] == 0.0


def test_perturbations_are_defined_for_both_class_regions() -> None:
    predictor, malicious = _trained()
    benign = {"signal": 0.0, "noise": 0.0}
    for features in (malicious, benign):
        report = evaluate_fidelity(predictor, features, ["signal"])
        assert report["defined"] is True
        assert report["positive_class"] == "MALICIOUS"


def test_missing_median_leaves_the_gap_undefined() -> None:
    predictor, features = _trained()
    predictor.metadata["feature_medians"].pop("signal")
    report = evaluate_fidelity(predictor, features, ["signal"])
    assert report["defined"] is False
    assert report["undefined_reason"] == "missing_training_median"


def test_gap_is_undefined_without_calibration_or_citations() -> None:
    predictor, features = _trained()
    predictor.calibrator = None
    undefined = evaluate_fidelity(predictor, features, ["signal"])
    assert undefined["defined"] is False
    assert undefined["undefined_reason"] == "uncalibrated_model"
