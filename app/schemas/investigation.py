"""Investigation records, including verdict provenance."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.evidence import EvidenceRecord
from app.schemas.experiment import ExperimentalCondition
from app.schemas.explanation import Explanation
from app.schemas.prediction import PredictedLabel
from app.schemas.verdict import VerdictLabel


class HistoryEvent(BaseModel):
    state: str
    at: datetime
    detail: dict = Field(default_factory=dict)


class EvidenceSufficiency(BaseModel):
    has_alert_flow: bool
    source_context: str
    destination_context: str
    evidence_count: int
    gaps: list[str]


class InvestigationDecision(BaseModel):
    """Stopping decision.

    `confidence_band` is the classifier band. `sufficiency` is the evidence
    assessment. Neither field is derived from the other.
    """

    kind: str
    reason: str
    confidence_band: str | None = None
    information_gap: str | None = None
    action: str | None = None
    sufficiency: EvidenceSufficiency


class InvestigationCreateRequest(BaseModel):
    alert_id: str = Field(min_length=1, max_length=64)
    model_id: str = Field(min_length=1, max_length=64)
    condition: ExperimentalCondition = "investigation_bounded_requery"
    generate_explanation: bool = True


class InvestigationRecord(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    investigation_id: str
    alert_id: str
    status: str
    condition: ExperimentalCondition
    model_id: str | None = None
    model_name: str | None = None
    model_version: str | None = None
    dataset_id: str | None = None
    dataset_version: str | None = None
    verdict: VerdictLabel | None = None
    predicted_label: PredictedLabel | None = None
    raw_scores: dict[str, float] | None = None
    calibrated_confidence: float | None = None
    calibrated_probabilities: dict[str, float] | None = None
    is_calibrated: bool | None = None
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    retrieval_actions: list[str] = Field(default_factory=list)
    history: list[HistoryEvent] = Field(default_factory=list)
    requery_rounds: int = 0
    retrieval_operations: int = 0
    retrieval_failures: int = 0
    decision_reason: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    duration_ms: float | None = None
    investigation_duration_ms: float | None = None
    error_code: str | None = None
    error_message: str | None = None
    explanation: Explanation | None = None
    explanation_error: str | None = None
    explanation_provider: str | None = None
