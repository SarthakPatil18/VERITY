"""Deterministic explanation grounded in the verdict and model contributions.

This is not a language model. Records say provider='template' so it is not
reported as an LLM explanation.
"""

from __future__ import annotations

from app.core.security import sanitize_untrusted_text
from app.schemas.explanation import Explanation, ExplanationInput


class TemplateExplanationProvider:
    name = "template"

    def generate(self, packet: ExplanationInput) -> Explanation:
        contributions = packet.feature_contributions or {}
        ranked = sorted(contributions, key=lambda name: abs(contributions[name]), reverse=True)
        allowed = set(packet.allowed_features)
        cited = [name for name in ranked if name in allowed][:5]
        relationships = sorted(
            {
                sanitize_untrusted_text(item.get("relationship"), 80)
                for item in packet.evidence
                if item.get("relationship")
            }
        )
        evidence_ids = [
            sanitize_untrusted_text(item.get("evidence_id"), 80)
            for item in packet.evidence
            if item.get("evidence_id")
        ]
        confidence = (
            f"{packet.calibrated_confidence:.3f}"
            if packet.is_calibrated and packet.calibrated_confidence is not None
            else "unavailable"
        )
        limitations = [
            "This text did not change the verdict, the predicted label, or the confidence.",
            "The provider is a deterministic template, not a language model.",
            "Influential features are the largest absolute logistic contributions on this flow, when the model supplied them.",
            *packet.known_limitations,
        ]
        if not packet.is_calibrated:
            limitations.append(
                "The classifier score for this investigation is not a calibrated probability."
            )
        missing = []
        if not evidence_ids:
            missing.append("No retrieved evidence was attached to this investigation.")
        if not cited:
            missing.append("The model did not provide feature contributions to cite.")
        summary = (
            f"Investigation {packet.investigation_id} recorded verdict {packet.verdict}. "
            f"The classifier predicted {packet.predicted_label or 'no label'} "
            f"with calibrated confidence {confidence}."
        )
        return Explanation(
            provider=self.name,
            summary=summary,
            supporting_observations=[
                f"Decision reason: {packet.decision_reason or 'not recorded'}.",
                f"Evidence relationships present: {', '.join(relationships) if relationships else 'none'}.",
                f"Evidence records: {len(evidence_ids)}.",
            ],
            evidence_references=evidence_ids,
            interpretation=(
                "The verdict comes from the investigation policy applied to the classifier output. "
                "Neighboring flows, when present, were used as context for that policy and were not "
                "written into the classifier's feature vector."
            ),
            missing_information=missing,
            limitations=limitations,
            influential_features=cited,
        )
