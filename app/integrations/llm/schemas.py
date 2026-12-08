"""Prompt payload helpers. Evidence strings are sanitized before they are wrapped."""

from __future__ import annotations

import json

from app.core.security import sanitize_untrusted_text
from app.schemas.explanation import ExplanationInput


def build_user_payload(packet: ExplanationInput, evidence_limit: int = 20) -> str:
    evidence = []
    for item in packet.evidence[:evidence_limit]:
        evidence.append(
            {
                "evidence_id": sanitize_untrusted_text(item.get("evidence_id"), 80),
                "relationship": sanitize_untrusted_text(item.get("relationship"), 80),
                "source_file": sanitize_untrusted_text(item.get("source_file"), 120),
                "source_row": item.get("source_row"),
                "timestamp_raw": sanitize_untrusted_text(item.get("timestamp_raw"), 80),
                "source_ip": sanitize_untrusted_text(item.get("source_ip"), 80),
                "destination_ip": sanitize_untrusted_text(item.get("destination_ip"), 80),
            }
        )
    body = {
        "investigation_id": packet.investigation_id,
        "final_verdict": packet.verdict,
        "predicted_label": packet.predicted_label,
        "is_calibrated": packet.is_calibrated,
        "calibrated_confidence": packet.calibrated_confidence,
        "raw_scores_uncalibrated": packet.raw_scores,
        "decision_reason": packet.decision_reason,
        "model_name": packet.model_name,
        "model_version": packet.model_version,
        "allowed_features": list(packet.allowed_features),
        "feature_contributions": packet.feature_contributions,
        "known_limitations": list(packet.known_limitations),
        "evidence_omitted": max(0, len(packet.evidence) - evidence_limit),
    }
    return (
        "Explain the completed investigation using only this data.\n"
        "<untrusted_evidence>\n"
        + json.dumps({"case": body, "evidence": evidence}, default=str)
        + "\n</untrusted_evidence>"
    )
