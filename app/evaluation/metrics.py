"""Assemble experiment metrics from investigation outcomes and ground truth."""

from __future__ import annotations

import numpy as np

from app.core.constants import BENIGN_LABEL, MALICIOUS_LABEL, METRIC_DEFINITIONS, NEEDS_REVIEW_LABEL
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.evaluation.investigation import efficiency_report


def experiment_metrics(outcomes: list[dict], *, calibration_method: str) -> dict:
    """`outcomes` items include verdict, predicted_label, truth, and probabilities.

    Ground truth is joined here, after investigation, and is not an input to the controller.
    """
    if not outcomes:
        return {
            "n_alerts": 0,
            "n_finalized": 0,
            "n_needs_review": 0,
            "referral_rate": None,
            "classification_finalized": None,
            "strict_accuracy": None,
            "calibration": None,
            "investigation": efficiency_report([]),
            "faithfulness": None,
            "definitions": METRIC_DEFINITIONS,
        }
    verdicts = [row["verdict"] for row in outcomes]
    truths = [row["truth"] for row in outcomes]
    finalized = [row for row in outcomes if row["verdict"] in {BENIGN_LABEL, MALICIOUS_LABEL}]
    referred = sum(1 for verdict in verdicts if verdict == NEEDS_REVIEW_LABEL)
    classification = None
    if finalized:
        classification = classification_report(
            np.array([row["truth"] for row in finalized]),
            np.array([row["verdict"] for row in finalized]),
        )
    strict_correct = sum(
        1 for verdict, truth in zip(verdicts, truths, strict=True) if verdict == truth
    )
    calibrated_rows = [
        row
        for row in outcomes
        if row.get("probability_malicious") is not None
        and row.get("truth") in {BENIGN_LABEL, MALICIOUS_LABEL}
    ]
    calibration = None
    if calibrated_rows:
        y_true = np.array([1 if row["truth"] == MALICIOUS_LABEL else 0 for row in calibrated_rows])
        calibrated = np.array(
            [row["probability_malicious"] for row in calibrated_rows], dtype=float
        )
        raw = np.array(
            [
                row["raw_probability_malicious"]
                if row.get("raw_probability_malicious") is not None
                else row["probability_malicious"]
                for row in calibrated_rows
            ],
            dtype=float,
        )
        calibration = calibration_report(y_true, calibrated, raw, calibration_method)
    gaps = [row["fidelity_gap"] for row in outcomes if row.get("fidelity_gap") is not None]
    faithfulness = None
    if gaps:
        faithfulness = {
            "n": len(gaps),
            "mean_fidelity_gap": float(np.mean(gaps)),
            "formula": METRIC_DEFINITIONS["fidelity_gap"],
        }
    return {
        "n_alerts": len(outcomes),
        "n_finalized": len(finalized),
        "n_needs_review": referred,
        "referral_rate": referred / len(outcomes),
        "classification_finalized": classification,
        "strict_accuracy": strict_correct / len(outcomes),
        "calibration": calibration,
        "investigation": efficiency_report(outcomes),
        "faithfulness": faithfulness,
        "definitions": METRIC_DEFINITIONS,
    }
