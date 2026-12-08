"""The fidelity gap must follow the documented formula and move in the expected direction."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.core.constants import FIDELITY_GAP_FORMULA
from app.evaluation.faithfulness import evaluate_fidelity, fidelity_gap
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


def test_gap_is_undefined_without_calibration_or_citations() -> None:
    predictor, features = _trained()
    predictor.calibrator = None
    undefined = evaluate_fidelity(predictor, features, ["signal"])
    assert undefined["defined"] is False
    assert undefined["undefined_reason"] == "uncalibrated_model"
