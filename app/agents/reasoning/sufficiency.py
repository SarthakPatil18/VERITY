"""Evidence sufficiency, independent of classifier confidence.

A required gap is one of `same_source_ip` or `same_destination_ip`. Status
values:

- `retrieved`: at least one accepted record satisfies the relationship.
- `open`: the alert has that IP and the store reports unseen candidates.
- `unavailable`: the alert has that IP and the store has no unseen candidates.
- `attempted_empty`: the action was executed and returned nothing new.
- `missing_endpoint`: the alert flow has no IP for that relationship, so the
  question cannot be asked.
- `contradictory`: the action returned records, and none of them satisfy the
  relationship. Those records are not counted as evidence.

`evidence_count` is the number of distinct evidence ids.
"""

from __future__ import annotations

from app.schemas.evidence import ActionAvailability, EvidenceRecord
from app.schemas.investigation import EvidenceSufficiency

REQUIRED_GAPS = (
    ("same_source_ip", "source_context"),
    ("same_destination_ip", "destination_context"),
)

SUFFICIENCY_STATUSES = (
    "retrieved",
    "open",
    "unavailable",
    "attempted_empty",
    "missing_endpoint",
    "contradictory",
)


def evidence_matches_alert(
    source_ip: str | None,
    destination_ip: str | None,
    alert_evidence_id: str | None,
    record: EvidenceRecord,
) -> bool:
    """True when a record is the alert flow or a new flow for its stated relationship."""
    if record.relationship == "alert_flow":
        return True
    if alert_evidence_id and record.evidence_id == alert_evidence_id:
        return False
    if record.relationship == "same_source_ip":
        return bool(source_ip) and record.source_ip == source_ip
    if record.relationship == "same_destination_ip":
        return bool(destination_ip) and record.destination_ip == destination_ip
    if record.relationship == "same_conversation":
        return (
            bool(source_ip)
            and bool(destination_ip)
            and record.source_ip == source_ip
            and record.destination_ip == destination_ip
        )
    if record.relationship == "temporal_neighborhood":
        shares_source = bool(source_ip) and record.source_ip == source_ip
        shares_destination = bool(destination_ip) and record.destination_ip == destination_ip
        return shares_source or shares_destination
    return False


def assess_sufficiency(
    evidence: list[EvidenceRecord],
    availability: list[ActionAvailability],
    attempted: list[str],
    *,
    source_ip: str | None,
    destination_ip: str | None,
    contradictory: set[str] | None = None,
) -> EvidenceSufficiency:
    counts: dict[str, int] = {item.action: item.candidate_count for item in availability}
    contradictory_actions = contradictory or set()
    satisfying = {
        item.relationship
        for item in evidence
        if item.relationship != "alert_flow"
        and evidence_matches_alert(source_ip, destination_ip, None, item)
    }
    endpoint_present = {
        "same_source_ip": bool(source_ip),
        "same_destination_ip": bool(destination_ip),
    }
    statuses: dict[str, str] = {}
    for action, _name in REQUIRED_GAPS:
        if action in satisfying:
            statuses[action] = "retrieved"
        elif action in contradictory_actions:
            statuses[action] = "contradictory"
        elif action in attempted:
            statuses[action] = "attempted_empty"
        elif not endpoint_present[action]:
            statuses[action] = "missing_endpoint"
        elif counts.get(action, 0) <= 0:
            statuses[action] = "unavailable"
        else:
            statuses[action] = "open"
    gaps = [action for action, status in statuses.items() if status == "open"]
    return EvidenceSufficiency(
        has_alert_flow=any(item.relationship == "alert_flow" for item in evidence),
        source_context=statuses["same_source_ip"],
        destination_context=statuses["same_destination_ip"],
        evidence_count=len({item.evidence_id for item in evidence}),
        gaps=gaps,
    )
