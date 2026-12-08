"""Alert contracts. Client payloads cannot carry a ground-truth label."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.exceptions import AlertValidationError
from app.core.security import reject_forbidden_feature_keys

_MAX_ALERT_FEATURES = 256
_MAX_FEATURE_NAME = 128


class AlertCreateRequest(BaseModel):
    dataset_id: str | None = None
    evidence_id: str | None = None
    features: dict[str, float | None] | None = None
    source_ip: str | None = Field(default=None, max_length=80)
    destination_ip: str | None = Field(default=None, max_length=80)
    source_port: int | None = Field(default=None, ge=0, le=65535)
    destination_port: int | None = Field(default=None, ge=0, le=65535)
    protocol: int | None = Field(default=None, ge=0, le=255)
    timestamp: datetime | None = None

    @model_validator(mode="after")
    def one_source(self) -> AlertCreateRequest:
        from_dataset = bool(self.dataset_id or self.evidence_id)
        from_features = self.features is not None
        if self.dataset_id and not self.evidence_id:
            raise ValueError("dataset_id requires evidence_id.")
        if self.evidence_id and not self.dataset_id:
            raise ValueError("evidence_id requires dataset_id.")
        if from_dataset == from_features:
            raise ValueError("Provide either a dataset evidence id or a feature map, not both.")
        if self.features is not None:
            if len(self.features) > _MAX_ALERT_FEATURES:
                raise ValueError(f"An alert can carry at most {_MAX_ALERT_FEATURES} features.")
            if any(len(name) > _MAX_FEATURE_NAME for name in self.features):
                raise ValueError("A feature name exceeds 128 characters.")
        try:
            reject_forbidden_feature_keys(self.features)
        except AlertValidationError as exc:
            raise ValueError(exc.message) from exc
        return self


class AlertContext(BaseModel):
    """The alert as the controller and retriever see it. No label fields."""

    model_config = ConfigDict(extra="forbid")

    alert_id: str
    dataset_id: str | None = None
    evidence_id: str | None = None
    features: dict[str, float | None]
    source_ip: str | None = None
    destination_ip: str | None = None
    source_port: int | None = None
    destination_port: int | None = None
    protocol: int | None = None
    timestamp: datetime | None = None
    split: str | None = None
    source_file: str | None = None
    source_row: int | None = None


class AlertResponse(BaseModel):
    alert_id: str
    dataset_id: str | None
    evidence_id: str | None
    features: dict[str, float | None]
    identity: dict
    created_at: datetime


class AlertListResponse(BaseModel):
    items: list[AlertResponse]
    total: int
    limit: int
    offset: int
