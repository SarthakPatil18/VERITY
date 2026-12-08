"""Describe which context gaps are open, filled, empty, or unavailable."""

from __future__ import annotations

from app.schemas.evidence import ActionAvailability, EvidenceRecord
from app.schemas.investigation import EvidenceSufficiency

REQUIRED_GAPS = (
    ("same_source_ip", "source_context"),
    ("same_destination_ip", "destination_context"),
)


def assess_sufficiency(
    evidence: list[EvidenceRecord],
    availability: list[ActionAvailability],
    attempted: list[str],
) -> EvidenceSufficiency:
    counts: dict[str, int] = {item.action: item.candidate_count for item in availability}
    relationships = {item.relationship for item in evidence}
    statuses: dict[str, str] = {}
    for action, _name in REQUIRED_GAPS:
        if action in relationships:
            statuses[action] = "retrieved"
        elif action in attempted:
            statuses[action] = "attempted_empty"
        elif counts.get(action, 0) <= 0:
            statuses[action] = "unavailable"
        else:
            statuses[action] = "open"
    gaps = [action for action, status in statuses.items() if status == "open"]
    return EvidenceSufficiency(
        has_alert_flow=any(item.relationship == "alert_flow" for item in evidence),
        source_context=statuses["same_source_ip"],
        destination_context=statuses["same_destination_ip"],
        evidence_count=len(evidence),
        gaps=gaps,
    )
