"""Validate provider output against the evidence that was actually retrieved."""

from __future__ import annotations

from app.integrations.llm.base import ExplanationProvider
from app.schemas.explanation import Explanation, ExplanationInput


class ExplanationGenerator:
    def __init__(self, provider: ExplanationProvider) -> None:
        self._provider = provider

    @property
    def name(self) -> str:
        return self._provider.name

    def generate(self, packet: ExplanationInput) -> Explanation:
        explanation = self._provider.generate(packet)
        allowed = set(packet.allowed_features)
        known_ids = {str(item.get("evidence_id")) for item in packet.evidence}
        cited = []
        dropped_features = False
        for name in explanation.influential_features:
            if name in allowed and name not in cited:
                cited.append(name)
            else:
                dropped_features = True
        references = []
        dropped_refs = False
        for evidence_id in explanation.evidence_references:
            if evidence_id in known_ids and evidence_id not in references:
                references.append(evidence_id)
            else:
                dropped_refs = True
        limitations = list(explanation.limitations)
        if dropped_features:
            limitations.append(
                "Dropped influential-feature names that are not in the trained model."
            )
        if dropped_refs:
            limitations.append(
                "Removed evidence references that were not retrieved for this investigation."
            )
        limitations.append(
            "The explanation is read-only and was applied after the verdict was stored."
        )
        return explanation.model_copy(
            update={
                "provider": explanation.provider or self._provider.name,
                "influential_features": cited[:8],
                "evidence_references": references[:50],
                "supporting_observations": explanation.supporting_observations[:20],
                "missing_information": explanation.missing_information[:20],
                "limitations": limitations[:20],
            }
        )
