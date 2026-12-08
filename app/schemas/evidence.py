"""Evidence returned to an investigation. Labels are not part of this contract."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EvidenceRelationship = Literal[
    "alert_flow",
    "same_source_ip",
    "same_destination_ip",
    "same_conversation",
    "temporal_neighborhood",
]

RetrievalActionName = Literal[
    "initial",
    "same_source_ip",
    "same_destination_ip",
    "same_conversation",
    "temporal_neighborhood",
    "oracle_neighborhood",
]


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    dataset_id: str | None = None
    source_file: str
    source_row: int
    timestamp: datetime | None = None
    timestamp_raw: str | None = None
    retrieval_round: int = Field(ge=0)
    retrieval_action: RetrievalActionName
    retrieval_reason: str
    relationship: EvidenceRelationship
    source_ip: str | None = None
    destination_ip: str | None = None
    source_port: int | None = None
    destination_port: int | None = None
    protocol: int | None = None
    features: dict[str, float | None]


class RetrievalResult(BaseModel):
    records: list[EvidenceRecord]
    latency_ms: float
    candidate_count: int
    returned_count: int
    duplicates_suppressed: int = 0
    truncated: bool = False
    error: str | None = None

    @property
    def empty(self) -> bool:
        return self.returned_count == 0


class ActionAvailability(BaseModel):
    action: Literal[
        "same_source_ip",
        "same_destination_ip",
        "same_conversation",
        "temporal_neighborhood",
    ]
    candidate_count: int = Field(ge=0)
    information_gap: str
