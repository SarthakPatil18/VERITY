"""Repositories. Investigation explanation updates do not rewrite verdict columns."""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.logging import log_event
from app.core.timeutil import ensure_utc, utcnow
from app.schemas.investigation import InvestigationRecord
from app.storage.tables import (
    AlertTable,
    DatasetTable,
    ExperimentTable,
    GroundTruthTable,
    InvestigationTable,
    ModelTable,
)

logger = logging.getLogger(__name__)


def _dump(record: InvestigationRecord) -> dict:
    return record.model_dump(mode="json")


class DatasetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, row: DatasetTable) -> DatasetTable:
        self._session.add(row)
        try:
            self._session.commit()
        except IntegrityError:
            self._session.rollback()
            raise ConflictError(f"Dataset {row.id} is already registered.") from None
        return row

    def get(self, dataset_id: str) -> DatasetTable | None:
        return self._session.get(DatasetTable, dataset_id)

    def list(self, limit: int, offset: int) -> tuple[list[DatasetTable], int]:
        total = self._session.scalar(select(func.count()).select_from(DatasetTable)) or 0
        rows = self._session.scalars(
            select(DatasetTable)
            .order_by(DatasetTable.created_at.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return list(rows), int(total)


class ModelRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, row: ModelTable) -> ModelTable:
        self._session.add(row)
        self._session.commit()
        return row

    def get(self, model_id: str) -> ModelTable | None:
        return self._session.get(ModelTable, model_id)

    def list(self, limit: int, offset: int) -> tuple[list[ModelTable], int]:
        total = self._session.scalar(select(func.count()).select_from(ModelTable)) or 0
        rows = self._session.scalars(
            select(ModelTable).order_by(ModelTable.created_at.desc()).offset(offset).limit(limit)
        ).all()
        return list(rows), int(total)


class AlertRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, row: AlertTable) -> AlertTable:
        self._session.add(row)
        self._session.commit()
        return row

    def get(self, alert_id: str) -> AlertTable | None:
        return self._session.get(AlertTable, alert_id)

    def list(self, limit: int, offset: int) -> tuple[list[AlertTable], int]:
        total = self._session.scalar(select(func.count()).select_from(AlertTable)) or 0
        rows = self._session.scalars(
            select(AlertTable).order_by(AlertTable.created_at.desc()).offset(offset).limit(limit)
        ).all()
        return list(rows), int(total)


class GroundTruthRepository:
    """Read by evaluation only. Investigation code does not take this repository."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, alert_id: str, label_binary: str, label_original: str) -> None:
        self._session.add(
            GroundTruthTable(
                alert_id=alert_id,
                label_binary=label_binary,
                label_original=label_original,
            )
        )
        self._session.commit()

    def get(self, alert_id: str) -> GroundTruthTable | None:
        return self._session.get(GroundTruthTable, alert_id)


class InvestigationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def start(
        self,
        investigation_id: str,
        alert_id: str,
        condition: str,
        started_at: datetime,
        model_id: str | None,
        dataset_id: str | None,
    ) -> None:
        self._session.add(
            InvestigationTable(
                id=investigation_id,
                alert_id=alert_id,
                status="CREATED",
                condition=condition,
                model_id=model_id,
                dataset_id=dataset_id,
                started_at=started_at,
                requery_rounds=0,
                retrieval_operations=0,
                retrieval_failures=0,
            )
        )
        self._session.commit()

    def save_verdict(self, record: InvestigationRecord) -> None:
        row = self._require(record.investigation_id)
        payload = _dump(record)
        row.status = "VERDICT_RECORDED"
        row.model_name = record.model_name
        row.model_version = record.model_version
        row.dataset_version = record.dataset_version
        row.verdict = record.verdict
        row.predicted_label = record.predicted_label
        row.raw_scores_json = payload["raw_scores"]
        row.calibrated_confidence = record.calibrated_confidence
        row.calibrated_probabilities_json = payload["calibrated_probabilities"]
        row.is_calibrated = record.is_calibrated
        row.evidence_json = payload["evidence"]
        row.evidence_ids_json = record.evidence_ids
        row.retrieval_actions_json = record.retrieval_actions
        row.history_json = payload["history"]
        row.requery_rounds = record.requery_rounds
        row.retrieval_operations = record.retrieval_operations
        row.retrieval_failures = record.retrieval_failures
        row.decision_reason = record.decision_reason
        row.investigation_duration_ms = record.investigation_duration_ms
        row.error_code = record.error_code
        row.error_message = record.error_message
        self._session.commit()

    def save_explanation(self, investigation_id: str, explanation: dict, provider: str) -> None:
        row = self._committed(investigation_id)
        row.explanation_json = explanation
        row.explanation_provider = provider
        row.explanation_error = None
        self._session.commit()

    def save_explanation_error(self, investigation_id: str, message: str) -> None:
        row = self._committed(investigation_id)
        row.explanation_error = message
        self._session.commit()

    def mark_interrupted(self, investigation_id: str) -> None:
        """Record that work stopped before a verdict. Do not replace a saved verdict."""
        try:
            self._session.rollback()
            row = self._session.get(InvestigationTable, investigation_id, populate_existing=True)
            if row is None or row.verdict is not None or row.error_code is not None:
                return
            row.error_code = "investigation_interrupted"
            row.error_message = "The investigation stopped before a verdict was recorded."
            self._session.commit()
        except Exception as exc:
            log_event(
                logger,
                "verdict_persistence",
                level=logging.ERROR,
                category="application_error",
                outcome="not_recorded",
                investigation_id=investigation_id,
                exception_type=type(exc).__name__,
            )
            try:
                self._session.rollback()
            except Exception as rollback_exc:
                log_event(
                    logger,
                    "database_error",
                    level=logging.ERROR,
                    category="application_error",
                    outcome="rollback_failed",
                    investigation_id=investigation_id,
                    exception_type=type(rollback_exc).__name__,
                )

    def mark_completed(
        self,
        investigation_id: str,
        ended_at: datetime,
        duration_ms: float,
        history: list[dict],
    ) -> None:
        row = self._committed(investigation_id)
        row.status = "COMPLETED"
        row.ended_at = ended_at
        row.duration_ms = duration_ms
        row.history_json = history
        self._session.commit()

    def get(self, investigation_id: str) -> InvestigationRecord | None:
        row = self._session.get(InvestigationTable, investigation_id)
        if row is None:
            return None
        return _row_to_record(row)

    def _require(self, investigation_id: str) -> InvestigationTable:
        row = self._session.get(InvestigationTable, investigation_id)
        if row is None:
            raise KeyError(f"Investigation {investigation_id} was not started.")
        return row

    def _committed(self, investigation_id: str) -> InvestigationTable:
        """Reload the committed row so a later commit cannot flush a dirty verdict."""
        row = self._session.get(InvestigationTable, investigation_id, populate_existing=True)
        if row is None:
            raise KeyError(f"Investigation {investigation_id} was not started.")
        return row


class ExperimentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, row: ExperimentTable) -> ExperimentTable:
        self._session.add(row)
        try:
            self._session.commit()
        except IntegrityError as exc:
            fingerprint = row.run_fingerprint
            self._session.rollback()
            if fingerprint and _fingerprint_conflict(exc):
                existing = self.find_by_fingerprint(fingerprint)
                if existing is not None:
                    raise ConflictError(
                        f"Experiment {existing.id} already stores this configuration. "
                        "It was left unchanged. Set allow_repeat to store a new run beside it."
                    ) from None
            raise
        return row

    def get(self, experiment_id: str) -> ExperimentTable | None:
        return self._session.get(ExperimentTable, experiment_id)

    def find_by_fingerprint(self, fingerprint: str) -> ExperimentTable | None:
        """Return a completed or running row with this fingerprint. Do not modify it."""
        stored = self._session.scalar(
            select(ExperimentTable).where(
                ExperimentTable.run_fingerprint == fingerprint,
                ExperimentTable.status.in_(("COMPLETED", "RUNNING")),
            )
        )
        if stored is not None:
            return stored
        rows = self._session.scalars(
            select(ExperimentTable).where(ExperimentTable.run_fingerprint.is_(None))
        ).all()
        for row in rows:
            config = row.config_json or {}
            if config.get("run_fingerprint") != fingerprint:
                continue
            if row.status in {"COMPLETED", "RUNNING"}:
                return row
        return None

    def list(self, limit: int, offset: int) -> tuple[list[ExperimentTable], int]:
        total = self._session.scalar(select(func.count()).select_from(ExperimentTable)) or 0
        rows = self._session.scalars(
            select(ExperimentTable)
            .order_by(ExperimentTable.started_at.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return list(rows), int(total)

    def save(self, row: ExperimentTable) -> None:
        row.ended_at = row.ended_at or utcnow()
        self._session.commit()


def _row_to_record(row: InvestigationTable) -> InvestigationRecord:
    return InvestigationRecord.model_validate(
        {
            "investigation_id": row.id,
            "alert_id": row.alert_id,
            "status": row.status,
            "condition": row.condition,
            "model_id": row.model_id,
            "model_name": row.model_name,
            "model_version": row.model_version,
            "dataset_id": row.dataset_id,
            "dataset_version": row.dataset_version,
            "verdict": row.verdict,
            "predicted_label": row.predicted_label,
            "raw_scores": row.raw_scores_json,
            "calibrated_confidence": row.calibrated_confidence,
            "calibrated_probabilities": row.calibrated_probabilities_json,
            "is_calibrated": row.is_calibrated,
            "evidence": row.evidence_json or [],
            "evidence_ids": row.evidence_ids_json or [],
            "retrieval_actions": row.retrieval_actions_json or [],
            "history": row.history_json or [],
            "requery_rounds": row.requery_rounds,
            "retrieval_operations": row.retrieval_operations,
            "retrieval_failures": row.retrieval_failures,
            "decision_reason": row.decision_reason,
            "started_at": ensure_utc(row.started_at),
            "ended_at": ensure_utc(row.ended_at),
            "duration_ms": row.duration_ms,
            "investigation_duration_ms": row.investigation_duration_ms,
            "error_code": row.error_code,
            "error_message": row.error_message,
            "explanation": row.explanation_json,
            "explanation_error": row.explanation_error,
            "explanation_provider": row.explanation_provider,
        }
    )


def _fingerprint_conflict(exc: IntegrityError) -> bool:
    text = str(exc.orig).lower()
    return "run_fingerprint" in text and "foreign key" not in text
