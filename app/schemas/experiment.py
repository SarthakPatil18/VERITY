"""Experimental conditions and stored experiment records."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ExperimentalCondition = Literal[
    "ml_baseline",
    "investigation_no_requery",
    "investigation_bounded_requery",
    "oracle_retrieval",
]


class ExperimentCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    dataset_id: str = Field(min_length=1, max_length=64)
    model_id: str = Field(min_length=1, max_length=64)
    condition: ExperimentalCondition
    seed: int = 42
    split: Literal["test", "validation"] = "test"
    limit: int | None = Field(default=None, ge=1, le=100_000)
    generate_explanation: bool = True
    faithfulness_sample_size: int = Field(default=20, ge=0, le=200)
    allow_repeat: bool = False


class ExperimentResponse(BaseModel):
    experiment_id: str
    name: str
    status: str
    condition: str
    dataset_id: str
    dataset_version: str | None
    model_id: str
    model_version: str | None
    seed: int
    config: dict
    metrics: dict | None
    limitations: list[str]
    investigation_ids: list[str]
    error: str | None
    started_at: datetime
    ended_at: datetime | None


class ExperimentListResponse(BaseModel):
    items: list[ExperimentResponse]
    total: int
    limit: int
    offset: int


class MetricsResponse(BaseModel):
    definitions: dict[str, str]
    experiment_id: str | None = None
    metrics: dict | None = None
    limitations: list[str] = Field(default_factory=list)
