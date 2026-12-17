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


class ExperimentCompareRequest(BaseModel):
    baseline_experiment_id: str = Field(min_length=1, max_length=64)
    candidate_experiment_id: str = Field(min_length=1, max_length=64)
    n_bootstrap: int = Field(default=1000, ge=100, le=10_000)
    seed: int = 42


class McNemarSummary(BaseModel):
    n_pairs: int
    n_a_only: int
    n_b_only: int
    accuracy_a: float | None
    accuracy_b: float | None
    accuracy_diff: float | None
    p_value: float | None


class BootstrapCI(BaseModel):
    mean_diff: float | None
    ci_low: float | None
    ci_high: float | None


class PairedBootstrapSummary(BaseModel):
    strict_accuracy_diff: BootstrapCI
    needs_review_rate_diff: BootstrapCI
    mean_latency_ms_diff: BootstrapCI


class ExperimentCompareResponse(BaseModel):
    baseline_experiment_id: str
    candidate_experiment_id: str
    condition_a: str | None
    condition_b: str | None
    cohort_sha256: str | None
    n_paired: int
    n_bootstrap: int
    seed: int
    mcnemar_strict_accuracy: McNemarSummary
    mcnemar_both_finalized_accuracy: McNemarSummary
    paired_bootstrap: PairedBootstrapSummary
    limitations: list[str]
