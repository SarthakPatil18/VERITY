"""Brier score and reliability bins for calibrated and uncalibrated scores."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


def calibration_report(
    y_true: np.ndarray,
    calibrated_malicious: np.ndarray,
    uncalibrated_malicious: np.ndarray,
    method: str,
    n_bins: int = 10,
) -> dict:
    y_true = np.asarray(y_true).astype(int)
    calibrated = np.asarray(calibrated_malicious, dtype=float).reshape(-1)
    uncalibrated = np.asarray(uncalibrated_malicious, dtype=float).reshape(-1)
    if y_true.size == 0 or calibrated.size == 0 or uncalibrated.size == 0:
        raise ValueError("Calibration metrics require at least one case.")
    if not (y_true.shape[0] == calibrated.shape[0] == uncalibrated.shape[0]):
        raise ValueError("Calibration labels and probabilities have different lengths.")
    calibrated = np.clip(calibrated, 0.0, 1.0)
    uncalibrated = np.clip(uncalibrated, 0.0, 1.0)
    bins = reliability_bins(y_true, calibrated, n_bins)
    has_both_classes = int(np.unique(y_true).size) == 2
    return {
        "method": method,
        "brier_score_calibrated": float(brier_score_loss(y_true, calibrated)),
        "brier_score_uncalibrated": float(brier_score_loss(y_true, uncalibrated)),
        "roc_auc_calibrated": float(roc_auc_score(y_true, calibrated))
        if has_both_classes
        else None,
        "roc_auc_uncalibrated": (
            float(roc_auc_score(y_true, uncalibrated)) if has_both_classes else None
        ),
        "pr_auc_calibrated": (
            float(average_precision_score(y_true, calibrated)) if has_both_classes else None
        ),
        "pr_auc_uncalibrated": (
            float(average_precision_score(y_true, uncalibrated)) if has_both_classes else None
        ),
        "expected_calibration_error": expected_calibration_error(y_true, calibrated, n_bins),
        "reliability_bins": bins,
        "note": (
            "brier_score_uncalibrated uses the base classifier predict_proba. "
            "It is not a calibrated probability. The primary score is brier_score_calibrated. "
            "expected_calibration_error is the count-weighted mean absolute gap between "
            "bin confidence and the positive fraction, on equal-width bins of [0, 1]."
        ),
    }


def expected_calibration_error(
    y_true: np.ndarray, probabilities: np.ndarray, n_bins: int = 10
) -> float:
    """Count-weighted absolute gap between bin confidence and observed frequency."""
    total = int(np.asarray(y_true).shape[0])
    if total == 0:
        raise ValueError("Calibration metrics require at least one case.")
    gap = 0.0
    for row in reliability_bins(y_true, probabilities, n_bins):
        gap += (row["count"] / total) * abs(row["mean_predicted"] - row["fraction_positive"])
    return float(gap)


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
