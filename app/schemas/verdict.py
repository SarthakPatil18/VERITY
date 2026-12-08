"""Verdict labels produced by the investigation policy."""

from __future__ import annotations

from typing import Literal

VerdictLabel = Literal["BENIGN", "MALICIOUS", "NEEDS_REVIEW"]
DecisionKind = Literal["FINALIZE", "REQUERY", "NEEDS_REVIEW"]


VERDICT_FIELDS = (
    "verdict",
    "predicted_label",
    "raw_scores",
    "calibrated_confidence",
    "calibrated_probabilities",
    "is_calibrated",
    "decision_reason",
)
