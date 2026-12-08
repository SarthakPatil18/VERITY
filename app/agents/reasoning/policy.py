"""Stopping policy.

Confidence and evidence sufficiency are separate. Additional flows do not
change the classifier score. They can change the disposition only for a
borderline calibrated probability, and only when a required context gap can
actually be filled.

Low confidence does not trigger retrieval: unlabeled neighbor flows are not
treated as proof, so retrieval would not change the verdict. High confidence
finalizes on the alert flow alone.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.reasoning.sufficiency import assess_sufficiency
from app.agents.requery.policy import select_request
from app.schemas.evidence import ActionAvailability, EvidenceRecord
from app.schemas.investigation import InvestigationDecision
from app.schemas.prediction import PredictionResult


@dataclass(frozen=True)
class PolicyConfig:
    finalize_confidence: float = 0.85
    review_confidence: float = 0.55
    max_records: int = 50


class RequeryPolicy:
    def __init__(self, config: PolicyConfig) -> None:
        self._config = config

    def decide(
        self,
        *,
        prediction: PredictionResult,
        evidence: list[EvidenceRecord],
        availability: list[ActionAvailability],
        attempted: list[str],
        rounds_used: int,
        max_rounds: int,
        requery_enabled: bool,
    ) -> InvestigationDecision:
        sufficiency = assess_sufficiency(evidence, availability, attempted)
        if not prediction.is_calibrated or prediction.calibrated_confidence is None:
            return _decision("NEEDS_REVIEW", "uncalibrated_score", sufficiency)
        confidence = prediction.calibrated_confidence
        if confidence >= self._config.finalize_confidence:
            return _decision("FINALIZE", "high_calibrated_confidence", sufficiency)
        if confidence < self._config.review_confidence:
            return _decision("NEEDS_REVIEW", "low_calibrated_confidence", sufficiency)

        if requery_enabled and sufficiency.gaps and rounds_used < max_rounds:
            request = select_request(
                availability, sufficiency.gaps, max_records=self._config.max_records
            )
            if request is not None:
                return InvestigationDecision(
                    kind="REQUERY",
                    reason=request.reason,
                    information_gap=request.information_gap,
                    action=request.action,
                    sufficiency=sufficiency,
                )
        source = sufficiency.source_context
        destination = sufficiency.destination_context
        if source == "attempted_empty" or destination == "attempted_empty":
            return _decision("NEEDS_REVIEW", "no_new_evidence", sufficiency)
        if source == "open" or destination == "open":
            reason = "requery_budget_exhausted" if requery_enabled else "context_not_retrieved"
            return _decision("NEEDS_REVIEW", reason, sufficiency)
        return _decision("FINALIZE", "borderline_context_resolved", sufficiency)


def _decision(kind: str, reason: str, sufficiency) -> InvestigationDecision:
    return InvestigationDecision(kind=kind, reason=reason, sufficiency=sufficiency)
