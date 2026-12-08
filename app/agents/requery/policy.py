"""Choose the next required gap that still has unseen candidate flows."""

from __future__ import annotations

from app.agents.reasoning.sufficiency import REQUIRED_GAPS
from app.schemas.evidence import ActionAvailability
from app.schemas.requery import RequeryRequest

_REASONS = {
    "same_source_ip": (
        "source_context",
        "Calibrated confidence is borderline and other flows from this source IP have not been retrieved.",
    ),
    "same_destination_ip": (
        "destination_context",
        "Calibrated confidence is borderline and other flows to this destination IP have not been retrieved.",
    ),
}


def select_request(
    availability: list[ActionAvailability],
    open_gaps: list[str],
    *,
    max_records: int,
) -> RequeryRequest | None:
    counts: dict[str, int] = {item.action: item.candidate_count for item in availability}
    for action, _name in REQUIRED_GAPS:
        if action in open_gaps and counts.get(action, 0) > 0:
            gap, reason = _REASONS[action]
            return RequeryRequest(
                action=action,  # type: ignore[arg-type]
                information_gap=gap,
                reason=reason,
                max_records=max_records,
            )
    return None
