"""Create alerts from a dataset flow or from submitted features.

Dataset creation copies the label into the ground-truth table and does not
put it on the alert row.
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.security import reject_forbidden_feature_keys
from app.core.timeutil import utcnow
from app.schemas.alert import AlertContext, AlertCreateRequest, AlertResponse
from app.services.dataset_cache import DatasetCache
from app.storage.repositories import AlertRepository, DatasetRepository, GroundTruthRepository
from app.storage.tables import AlertTable


class AlertService:
    def __init__(self, session: Session, settings: Settings, cache: DatasetCache) -> None:
        self._settings = settings
        self._cache = cache
        self._alerts = AlertRepository(session)
        self._datasets = DatasetRepository(session)
        self._truth = GroundTruthRepository(session)

    def create(self, request: AlertCreateRequest) -> AlertResponse:
        if request.dataset_id and request.evidence_id:
            return self.create_from_dataset(request.dataset_id, request.evidence_id)
        reject_forbidden_feature_keys(request.features)
        alert_id = str(uuid4())
        identity = {
            "source_ip": request.source_ip,
            "destination_ip": request.destination_ip,
            "source_port": request.source_port,
            "destination_port": request.destination_port,
            "protocol": request.protocol,
            "timestamp": request.timestamp.isoformat() if request.timestamp else None,
            "split": None,
            "source_file": "alert_submission",
            "source_row": None,
        }
        row = AlertTable(
            id=alert_id,
            dataset_id=None,
            evidence_id=None,
            features_json=request.features or {},
            identity_json=identity,
            created_at=utcnow(),
        )
        self._alerts.add(row)
        return _to_response(row)

    def create_from_dataset(self, dataset_id: str, evidence_id: str) -> AlertResponse:
        dataset = self._datasets.get(dataset_id)
        if dataset is None:
            raise NotFoundError(f"Dataset {dataset_id} was not found.")
        store = self._cache.store(
            dataset.id,
            _path(dataset.artifact_path),
            dataset.content_hash,
            self._settings.artifact_dir,
            split=None,
            max_records=self._settings.max_evidence_per_action,
            temporal_window_seconds=self._settings.temporal_window_seconds,
        )
        flow = store.get_flow(evidence_id)
        if flow is None:
            raise NotFoundError(f"Evidence {evidence_id} was not found in dataset {dataset_id}.")
        labels = store.label_for(evidence_id)
        if labels is None:
            raise NotFoundError(f"Evidence {evidence_id} has no stored label.")
        alert_id = str(uuid4())
        identity = {
            "source_ip": flow.source_ip,
            "destination_ip": flow.destination_ip,
            "source_port": flow.source_port,
            "destination_port": flow.destination_port,
            "protocol": flow.protocol,
            "timestamp": flow.timestamp.isoformat()
            if isinstance(flow.timestamp, datetime)
            else None,
            "split": flow.split,
            "source_file": flow.source_file,
            "source_row": flow.source_row,
        }
        row = AlertTable(
            id=alert_id,
            dataset_id=dataset.id,
            evidence_id=flow.evidence_id,
            features_json=flow.features,
            identity_json=identity,
            created_at=utcnow(),
        )
        self._alerts.add(row)
        self._truth.add(alert_id, labels[0], labels[1])
        return _to_response(row)

    def get(self, alert_id: str) -> AlertResponse:
        row = self._alerts.get(alert_id)
        if row is None:
            raise NotFoundError(f"Alert {alert_id} was not found.")
        return _to_response(row)

    def list(self, limit: int, offset: int) -> tuple[list[AlertResponse], int]:
        rows, total = self._alerts.list(limit, offset)
        return [_to_response(row) for row in rows], total

    def context_for(self, alert_id: str) -> AlertContext:
        row = self._alerts.get(alert_id)
        if row is None:
            raise NotFoundError(f"Alert {alert_id} was not found.")
        identity = row.identity_json or {}
        timestamp = identity.get("timestamp")
        parsed = datetime.fromisoformat(timestamp) if isinstance(timestamp, str) else None
        return AlertContext(
            alert_id=row.id,
            dataset_id=row.dataset_id,
            evidence_id=row.evidence_id,
            features=row.features_json,
            source_ip=identity.get("source_ip"),
            destination_ip=identity.get("destination_ip"),
            source_port=identity.get("source_port"),
            destination_port=identity.get("destination_port"),
            protocol=identity.get("protocol"),
            timestamp=parsed,
            split=identity.get("split"),
            source_file=identity.get("source_file"),
            source_row=identity.get("source_row"),
        )


def _path(value: str):
    from pathlib import Path

    return Path(value)


def _to_response(row: AlertTable) -> AlertResponse:
    return AlertResponse(
        alert_id=row.id,
        dataset_id=row.dataset_id,
        evidence_id=row.evidence_id,
        features=row.features_json,
        identity=row.identity_json,
        created_at=row.created_at,
    )
