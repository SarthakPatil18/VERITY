"""Relational tables for metadata and investigation provenance.

Flow tables and model binaries are stored as files under the artifact directory.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.timeutil import utcnow


class Base(DeclarativeBase):
    pass


class DatasetTable(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(32))
    content_hash: Mapped[str] = mapped_column(String(64))
    split_strategy: Mapped[str] = mapped_column(String(64))
    artifact_path: Mapped[str] = mapped_column(String(1024))
    metadata_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModelTable(Base):
    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(128))
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64))
    calibration_method: Mapped[str] = mapped_column(String(32))
    artifact_path: Mapped[str] = mapped_column(String(1024))
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    metadata_json: Mapped[dict] = mapped_column(JSON)
    metrics_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertTable(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dataset_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id"), nullable=True)
    evidence_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    features_json: Mapped[dict] = mapped_column(JSON)
    identity_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GroundTruthTable(Base):
    """Labels live here so prediction and re-query code do not read them."""

    __tablename__ = "ground_truth"

    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id"), primary_key=True)
    label_binary: Mapped[str] = mapped_column(String(16))
    label_original: Mapped[str] = mapped_column(String(200))


class InvestigationTable(Base):
    __tablename__ = "investigations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id"))
    status: Mapped[str] = mapped_column(String(32))
    condition: Mapped[str] = mapped_column(String(64))
    model_id: Mapped[str | None] = mapped_column(ForeignKey("models.id"), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    dataset_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id"), nullable=True)
    dataset_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(32), nullable=True)
    predicted_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_scores_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    calibrated_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    calibrated_probabilities_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_calibrated: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    evidence_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    evidence_ids_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    retrieval_actions_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    history_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    requery_rounds: Mapped[int] = mapped_column(Integer, default=0)
    retrieval_operations: Mapped[int] = mapped_column(Integer, default=0)
    retrieval_failures: Mapped[int] = mapped_column(Integer, default=0)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    investigation_duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    explanation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ExperimentTable(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(32))
    condition: Mapped[str] = mapped_column(String(64))
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), nullable=False)
    model_id: Mapped[str] = mapped_column(ForeignKey("models.id"), nullable=False)
    dataset_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    seed: Mapped[int] = mapped_column(Integer)
    run_fingerprint: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    config_json: Mapped[dict] = mapped_column(JSON)
    metrics_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    limitations_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    investigation_ids_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
