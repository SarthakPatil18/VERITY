"""Register a prepared CICIDS2017 dataset and its file artifact."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, DatasetValidationError, NotFoundError, VerityError
from app.core.files import restrict_directory, restrict_file
from app.core.logging import log_event
from app.core.security import resolve_under_root
from app.core.timeutil import utcnow
from app.data.frames import write_frame
from app.data.pipeline import PreparedDataset, prepare_cicids2017
from app.schemas.dataset import DatasetResponse
from app.storage.repositories import DatasetRepository
from app.storage.tables import DatasetTable

logger = logging.getLogger(__name__)


class DatasetService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._settings = settings
        self._repository = DatasetRepository(session)

    def ingest(
        self,
        *,
        dataset_id: str,
        relative_path: str,
        name: str,
        source: str,
        version: str | None,
        seed: int,
    ) -> DatasetResponse:
        started = time.perf_counter()
        try:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", dataset_id):
                raise DatasetValidationError(
                    "dataset_id must be 1-64 characters of letters, numbers, "
                    "underscores, or hyphens."
                )
            if self._repository.get(dataset_id) is not None:
                raise ConflictError(f"Dataset {dataset_id} is already registered.")
            path = resolve_under_root(self._settings.data_dir, relative_path)
            if not path.exists():
                raise DatasetValidationError(
                    "Dataset path does not exist inside the data directory."
                )
            prepared = prepare_cicids2017(
                path,
                seed=seed,
                train_fraction=self._settings.train_fraction,
                validation_fraction=self._settings.validation_fraction,
                max_bytes=self._settings.max_dataset_bytes,
                max_rows=self._settings.max_dataset_rows,
            )
        except VerityError as exc:
            _log_ingestion(
                started,
                dataset_id=dataset_id,
                outcome=exc.code,
                level=logging.WARNING,
            )
            raise
        return self.register_prepared(
            prepared,
            dataset_id=dataset_id,
            name=name,
            source=source,
            version=version,
            started=started,
        )

    def register_prepared(
        self,
        prepared: PreparedDataset,
        *,
        name: str,
        source: str,
        version: str | None,
        dataset_id: str | None = None,
        started: float | None = None,
    ) -> DatasetResponse:
        from uuid import uuid4

        dataset_id = dataset_id or str(uuid4())
        started = time.perf_counter() if started is None else started
        try:
            response = self._store_prepared(
                prepared,
                dataset_id=dataset_id,
                name=name,
                source=source,
                version=version,
            )
        except VerityError as exc:
            _log_ingestion(
                started,
                dataset_id=dataset_id,
                outcome=exc.code,
                level=logging.WARNING,
            )
            raise
        split = prepared.metadata.get("split") or {}
        _log_ingestion(
            started,
            dataset_id=dataset_id,
            outcome="ok",
            level=logging.INFO,
            rows=int(prepared.frame.shape[0]),
            split_strategy=split.get("split_strategy"),
        )
        return response

    def _store_prepared(
        self,
        prepared: PreparedDataset,
        *,
        dataset_id: str,
        name: str,
        source: str,
        version: str | None,
    ) -> DatasetResponse:
        directory = self._settings.artifact_dir / "datasets" / dataset_id
        restrict_directory(directory)
        frame_path, frame_digest = write_frame(directory, prepared.frame)
        metadata = dict(prepared.metadata)
        metadata["frame_format"] = "csv"
        metadata["frame_sha256"] = frame_digest
        metadata_path = directory / "metadata.json"
        metadata_path.write_text(
            json.dumps(metadata, indent=2, default=str),
            encoding="utf-8",
        )
        restrict_file(metadata_path)
        now = utcnow()
        row = DatasetTable(
            id=dataset_id,
            name=name,
            version=version or prepared.content_hash[:16],
            source=source,
            status="ingested",
            content_hash=prepared.content_hash,
            split_strategy=prepared.metadata["split"]["split_strategy"],
            artifact_path=str(frame_path),
            metadata_json=metadata,
            created_at=now,
            updated_at=now,
        )
        self._repository.add(row)
        return _to_response(row)

    def list(self, limit: int, offset: int) -> tuple[list[DatasetResponse], int]:
        rows, total = self._repository.list(limit, offset)
        return [_to_response(row) for row in rows], total

    def get(self, dataset_id: str) -> DatasetResponse:
        row = self._repository.get(dataset_id)
        if row is None:
            raise NotFoundError(f"Dataset {dataset_id} was not found.")
        return _to_response(row)

    def require_row(self, dataset_id: str) -> DatasetTable:
        row = self._repository.get(dataset_id)
        if row is None:
            raise NotFoundError(f"Dataset {dataset_id} was not found.")
        return row


def _log_ingestion(
    started: float,
    *,
    dataset_id: str,
    outcome: str,
    level: int,
    rows: int | None = None,
    split_strategy: object = None,
) -> None:
    log_event(
        logger,
        "dataset_ingestion",
        level=level,
        category="expected",
        outcome=outcome,
        dataset_id=dataset_id,
        rows=rows,
        split_strategy=split_strategy,
        duration_ms=(time.perf_counter() - started) * 1000.0,
    )


def _to_response(row: DatasetTable) -> DatasetResponse:
    return DatasetResponse(
        dataset_id=row.id,
        name=row.name,
        version=row.version,
        source=row.source,
        status=row.status,
        content_hash=row.content_hash,
        split_strategy=row.split_strategy,
        created_at=row.created_at,
        updated_at=row.updated_at,
        metadata=row.metadata_json,
    )


def prepare_path(path: Path, settings: Settings, seed: int) -> PreparedDataset:
    return prepare_cicids2017(
        path,
        seed=seed,
        train_fraction=settings.train_fraction,
        validation_fraction=settings.validation_fraction,
        max_bytes=settings.max_dataset_bytes,
        max_rows=settings.max_dataset_rows,
    )
