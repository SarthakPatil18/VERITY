"""Classifier outputs. Raw scores and calibrated probabilities are separate."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PredictedLabel = Literal["BENIGN", "MALICIOUS"]


class PredictionResult(BaseModel):
    """A single alert-flow prediction.

    `raw_scores` come from the base classifier's `predict_proba` and are not
    calibrated probabilities. `calibrated_confidence` is set only when a
    calibrator was applied, and it is the calibrated probability of the
    predicted class.
    """

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    model_name: str
    model_version: str
    predicted_label: PredictedLabel
    raw_scores: dict[str, float]
    calibrated_confidence: float | None = None
    calibrated_probabilities: dict[str, float] | None = None
    is_calibrated: bool
    feature_contributions: dict[str, float] | None = None
    algorithm: str = "logistic_regression"


class ModelTrainRequest(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=64)
    name: str = Field(default="logistic_baseline", min_length=1, max_length=200)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    calibration: Literal["sigmoid", "isotonic"] = "sigmoid"


class ModelEvaluateRequest(BaseModel):
    model_id: str
    split: Literal["train", "validation", "test"] = "test"


class ModelResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_id: str
    name: str
    version: str
    dataset_id: str
    dataset_version: str
    algorithm: str
    calibration_method: str
    artifact_sha256: str
    feature_names: list[str]
    split_strategy: str
    limitations: list[str]
    metrics: dict
    created_at: str


class ModelListResponse(BaseModel):
    items: list[ModelResponse]
    total: int
    limit: int
    offset: int


class EvaluationReport(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_id: str
    model_version: str
    dataset_id: str
    dataset_version: str
    split: str
    warning: str | None = None
    classification: dict
    calibration: dict
    limitations: list[str] = Field(default_factory=list)
