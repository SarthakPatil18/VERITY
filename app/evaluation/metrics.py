"""Assemble experiment metrics from investigation outcomes and ground truth."""

from __future__ import annotations

import numpy as np

from app.core.constants import BENIGN_LABEL, MALICIOUS_LABEL, METRIC_DEFINITIONS, NEEDS_REVIEW_LABEL
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.evaluation.faithfulness import LIMITATIONS
from app.evaluation.investigation import efficiency_report


def experiment_metrics(
    outcomes: list[dict],
    *,
    calibration_method: str,
    n_cohort: int | None = None,
    n_excluded: int = 0,
) -> dict:
    """`outcomes` items include verdict, predicted_label, truth, and probabilities.

    Ground truth is joined here, after investigation, and is not an input to the controller.
    """
    cohort_size = len(outcomes) + n_excluded if n_cohort is None else n_cohort
    if not outcomes:
        return {
            "n_cohort": cohort_size,
            "n_alerts": 0,
            "n_excluded": n_excluded,
            "n_finalized": 0,
            "n_needs_review": 0,
            "finalization_rate": None,
            "referral_rate": None,
            "needs_review_rate": None,
            "classification_population": "finalized_verdicts",
            "classification_finalized": None,
            "strict_accuracy": None,
            "calibration": None,
            "investigation": efficiency_report([]),
            "faithfulness": _faithfulness(outcomes),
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
        and row.get("raw_probability_malicious") is not None
        and row.get("truth") in {BENIGN_LABEL, MALICIOUS_LABEL}
    ]
    calibration = None
    if calibrated_rows:
        y_true = np.array([1 if row["truth"] == MALICIOUS_LABEL else 0 for row in calibrated_rows])
        calibrated = np.array(
            [row["probability_malicious"] for row in calibrated_rows], dtype=float
        )
        raw = np.array([row["raw_probability_malicious"] for row in calibrated_rows], dtype=float)
        calibration = calibration_report(y_true, calibrated, raw, calibration_method)
        calibration["n"] = len(calibrated_rows)
    scored = len(outcomes)
    return {
        "n_cohort": cohort_size,
        "n_alerts": scored,
        "n_excluded": n_excluded,
        "n_finalized": len(finalized),
        "n_needs_review": referred,
        "finalization_rate": len(finalized) / scored,
        "referral_rate": referred / scored,
        "needs_review_rate": referred / scored,
        "classification_population": "finalized_verdicts",
        "classification_finalized": classification,
        "strict_accuracy": strict_correct / scored,
        "calibration": calibration,
        "investigation": efficiency_report(outcomes),
        "faithfulness": _faithfulness(outcomes),
        "definitions": METRIC_DEFINITIONS,
    }


def _faithfulness(outcomes: list[dict]) -> dict:
    attempts = [row["fidelity"] for row in outcomes if isinstance(row.get("fidelity"), dict)]
    defined = [item for item in attempts if item.get("fidelity_gap") is not None]
    gaps = [float(item["fidelity_gap"]) for item in defined]
    influential = [
        float(item["influential_feature_impact"])
        for item in defined
        if item.get("influential_feature_impact") is not None
    ]
    control = [
        float(item["control_feature_impact"])
        for item in defined
        if item.get("control_feature_impact") is not None
    ]
    sample_ids = [
        str(row["evidence_id"])
        for row in outcomes
        if isinstance(row.get("fidelity"), dict) and row.get("evidence_id")
    ]
    return {
        "n": len(defined),
        "n_attempted": len(attempts),
        "n_defined": len(defined),
        "n_undefined": len(attempts) - len(defined),
        "sample_evidence_ids": sample_ids,
        "mean_fidelity_gap": float(np.mean(gaps)) if gaps else None,
        "mean_influential_feature_impact": float(np.mean(influential)) if influential else None,
        "mean_control_feature_impact": float(np.mean(control)) if control else None,
        "explanation_failures": int(sum(1 for row in outcomes if row.get("explanation_error"))),
        "formula": METRIC_DEFINITIONS["fidelity_gap"],
        "limitations": list(LIMITATIONS),
    }
