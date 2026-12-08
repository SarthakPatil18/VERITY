"""Cache prepared frames. Indexes are rebuilt per split from the cached frame."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pandas as pd

from app.core.exceptions import DatasetValidationError
from app.core.security import assert_under_root
from app.data.evidence_store.store import EvidenceStore
from app.data.frames import read_frame


class DatasetCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frames: dict[str, tuple[str, pd.DataFrame, dict]] = {}

    def load(
        self, dataset_id: str, artifact_path: Path, content_hash: str, artifact_root: Path
    ) -> tuple[pd.DataFrame, dict]:
        with self._lock:
            cached = self._frames.get(dataset_id)
            if cached and cached[0] == content_hash:
                return cached[1], cached[2]
        path = assert_under_root(artifact_root, artifact_path)
        metadata_path = path.with_name("metadata.json")
        if not metadata_path.is_file():
            raise DatasetValidationError("The dataset frame digest is missing.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        expected = metadata.get("frame_sha256")
        if not isinstance(expected, str) or len(expected) != 64:
            raise DatasetValidationError("The dataset frame digest is missing.")
        frame = read_frame(path, expected_sha256=expected)
        with self._lock:
            self._frames[dataset_id] = (content_hash, frame, metadata)
        return frame, metadata

    def store(
        self,
        dataset_id: str,
        artifact_path: Path,
        content_hash: str,
        artifact_root: Path,
        *,
        split: str | None,
        max_records: int,
        temporal_window_seconds: int,
    ) -> EvidenceStore:
        frame, metadata = self.load(dataset_id, artifact_path, content_hash, artifact_root)
        return EvidenceStore(
            frame,
            list(metadata["numeric_features"]),
            dataset_id=dataset_id,
            split=split,
            max_records=max_records,
            temporal_window_seconds=temporal_window_seconds,
        )
