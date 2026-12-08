"""Read-only explanation contract. It has no field that can replace a verdict."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Explanation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    provider: str
    summary: str
    supporting_observations: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    interpretation: str
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    influential_features: list[str] = Field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class ExplanationInput(BaseModel):
    """Immutable packet handed to an explanation provider."""

    model_config = ConfigDict(frozen=True, protected_namespaces=())

    investigation_id: str
    verdict: str
    predicted_label: str | None
    raw_scores: dict[str, float] | None
    calibrated_confidence: float | None
    is_calibrated: bool | None
    decision_reason: str | None
    model_name: str | None
    model_version: str | None
    feature_contributions: dict[str, float] | None
    allowed_features: tuple[str, ...]
    evidence: tuple[dict, ...]
    known_limitations: tuple[str, ...]
    condition: str
