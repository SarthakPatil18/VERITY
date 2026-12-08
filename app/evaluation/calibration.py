"""Brier score and reliability bins for calibrated and uncalibrated scores."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import brier_score_loss


def calibration_report(
    y_true: np.ndarray,
    calibrated_malicious: np.ndarray,
    uncalibrated_malicious: np.ndarray,
    method: str,
    n_bins: int = 10,
) -> dict:
    y_true = np.asarray(y_true).astype(int)
    calibrated = np.clip(np.asarray(calibrated_malicious, dtype=float), 0.0, 1.0)
    uncalibrated = np.clip(np.asarray(uncalibrated_malicious, dtype=float), 0.0, 1.0)
    return {
        "method": method,
        "brier_score_calibrated": float(brier_score_loss(y_true, calibrated)),
        "brier_score_uncalibrated": float(brier_score_loss(y_true, uncalibrated)),
        "reliability_bins": reliability_bins(y_true, calibrated, n_bins),
        "note": (
            "brier_score_uncalibrated uses the base classifier predict_proba. "
            "It is not a calibrated probability. The primary score is brier_score_calibrated."
        ),
    }


def reliability_bins(y_true: np.ndarray, probabilities: np.ndarray, n_bins: int = 10) -> list[dict]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    rows: list[dict] = []
    for index in range(n_bins):
        lower = float(edges[index])
        upper = float(edges[index + 1])
        if index == n_bins - 1:
            mask = (probabilities >= lower) & (probabilities <= upper)
        else:
            mask = (probabilities >= lower) & (probabilities < upper)
        count = int(mask.sum())
        if count == 0:
            continue
        rows.append(
            {
                "bin_lower": lower,
                "bin_upper": upper,
                "count": count,
                "mean_predicted": float(probabilities[mask].mean()),
                "fraction_positive": float(y_true[mask].mean()),
            }
        )
    return rows
