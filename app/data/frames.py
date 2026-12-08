"""Dataset frames are CSV plus a digest. They are never pickle."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pandas as pd

from app.core.exceptions import DatasetValidationError
from app.core.files import restrict_directory, restrict_file

FRAME_FILENAME = "flows.csv"
FRAME_FORMAT = "csv"


def write_frame(directory: Path, frame: pd.DataFrame) -> tuple[Path, str]:
    """Write a CSV frame and return its path and SHA-256."""
    restrict_directory(directory)
    payload = frame.to_csv(index=False).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    path = directory / FRAME_FILENAME
    path.write_bytes(payload)
    restrict_file(path)
    return path, digest


def read_frame(path: Path, *, expected_sha256: str) -> pd.DataFrame:
    """Load a CSV frame after its digest matches. Pickle names are refused."""
    if _is_pickle_name(path):
        raise DatasetValidationError("Dataset frames are CSV. A pickle frame is refused.")
    if not path.is_file():
        raise DatasetValidationError("No dataset frame was found.")
    payload = path.read_bytes()
    if payload.startswith(b"\x80"):
        raise DatasetValidationError("Dataset frames are CSV. A pickle frame is refused.")
    digest = hashlib.sha256(payload).hexdigest()
    if digest != expected_sha256:
        raise DatasetValidationError(
            "The dataset frame hash does not match the digest stored for this dataset."
        )
    try:
        frame = pd.read_csv(io.BytesIO(payload), low_memory=False)
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as exc:
        raise DatasetValidationError("The dataset frame could not be read.") from exc
    if "timestamp_parsed" in frame.columns:
        # Timestamp is a datetime, which is what the evidence store requires.
        frame["timestamp_parsed"] = pd.to_datetime(frame["timestamp_parsed"], errors="coerce")
    return frame


def load_dataset_frame(artifact_dir: Path, dataset_id: str) -> pd.DataFrame:
    """Load the frame written for a dataset id, checking the stored digest."""
    folder = artifact_dir / "datasets" / dataset_id
    metadata_path = folder / "metadata.json"
    if not metadata_path.is_file():
        raise DatasetValidationError("The dataset frame digest is missing.")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    expected = metadata.get("frame_sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise DatasetValidationError("The dataset frame digest is missing.")
    return read_frame(folder / FRAME_FILENAME, expected_sha256=expected)


def _is_pickle_name(path: Path) -> bool:
    name = path.name.lower()
    return name.endswith(".pkl") or name.endswith(".pickle")
