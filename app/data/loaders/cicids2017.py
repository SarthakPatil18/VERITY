"""Load CICIDS2017 flow CSVs. Both the flow export and the ML-only CSV are accepted."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pandas as pd

from app.core.constants import ABSOLUTE_MAX_DATASET_BYTES, ABSOLUTE_MAX_DATASET_ROWS
from app.core.exceptions import DatasetValidationError
from app.core.security import assert_total_size
from app.data.columns import dedupe_column_names, normalize_column_name

_CHUNK_ROWS = 50_000


def discover_csv_files(path: Path) -> list[Path]:
    root = path.resolve()
    if path.is_file():
        return [_confine_csv(root.parent, path)]
    if not path.is_dir():
        raise DatasetValidationError("Dataset path does not exist inside the data directory.")
    files = sorted(item for item in path.rglob("*.csv") if item.is_file())
    if not files:
        raise DatasetValidationError(f"No CSV files found under {path.name}.")
    return [_confine_csv(root, item) for item in files]


def _confine_csv(root: Path, item: Path) -> Path:
    """Reject a CSV symlink whose target leaves the dataset directory."""
    resolved = item.resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise DatasetValidationError(
            "A CSV path resolved outside the dataset directory and was rejected."
        )
    if resolved.suffix.lower() != ".csv":
        raise DatasetValidationError(f"{item.name} is not a CSV file.")
    return resolved


def load_csv_files(
    paths: list[Path], max_bytes: int, max_rows: int
) -> tuple[pd.DataFrame, list[str], int]:
    """Return the concatenated frame, dropped duplicate columns, and skipped row count.

    A row whose field count does not match the header is skipped and counted.
    It is not repaired. `source_row` is the index among parsed rows.

    The byte cap is applied to the bytes read, not only to `stat`. A file that
    grows after `stat`, or whose `stat` under-reports the size, is still rejected.
    Parsing stops once `max_rows` data rows, including skipped rows, are seen.
    """
    _check_limits(max_bytes, max_rows)
    assert_total_size(paths, max_bytes)
    frames: list[pd.DataFrame] = []
    dropped_columns: list[str] = []
    corrupt_rows = 0
    remaining_bytes = max_bytes
    remaining_rows = max_rows
    for path in paths:
        payload = _read_capped(path, remaining_bytes)
        remaining_bytes -= len(payload)
        frame, dropped, skipped = _load_one(path.name, payload, remaining_rows)
        used = len(frame) + skipped
        if used > remaining_rows:
            raise DatasetValidationError(
                f"{path.name} exceeds the configured row limit of {max_rows}."
            )
        remaining_rows -= used
        dropped_columns.extend(dropped)
        corrupt_rows += skipped
        frames.append(frame)
    if not frames:
        raise DatasetValidationError("No rows were loaded.")
    return pd.concat(frames, ignore_index=True), sorted(set(dropped_columns)), corrupt_rows


def _check_limits(max_bytes: int, max_rows: int) -> None:
    if max_bytes < 1 or max_bytes > ABSOLUTE_MAX_DATASET_BYTES:
        raise DatasetValidationError(
            f"Dataset byte limit must be between 1 and {ABSOLUTE_MAX_DATASET_BYTES}."
        )
    if max_rows < 1 or max_rows > ABSOLUTE_MAX_DATASET_ROWS:
        raise DatasetValidationError(
            f"Dataset row limit must be between 1 and {ABSOLUTE_MAX_DATASET_ROWS}."
        )


def _read_capped(path: Path, max_bytes: int) -> bytes:
    try:
        with path.open("rb") as handle:
            payload = handle.read(max_bytes + 1)
    except OSError as exc:
        raise DatasetValidationError(f"{path.name} could not be read.") from exc
    if len(payload) > max_bytes:
        raise DatasetValidationError(
            f"Dataset files exceed the configured limit of {max_bytes} bytes."
        )
    return payload


def _header_names(payload: bytes, name: str) -> tuple[list[str], list[str]]:
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(f"{name} is not UTF-8.") from exc
    header = next(csv.reader(io.StringIO(text)), None)
    if header is None:
        raise DatasetValidationError(f"{name} is empty.")
    if not any(cell.strip() for cell in header):
        raise DatasetValidationError(f"{name} has no header.")
    normalized = [normalize_column_name(cell) for cell in header]
    if any(not column for column in normalized):
        raise DatasetValidationError(f"{name} has an empty column name.")
    return dedupe_column_names(normalized)


def _load_one(name: str, payload: bytes, max_rows: int) -> tuple[pd.DataFrame, list[str], int]:
    renamed, dropped = _header_names(payload, name)
    buffer = io.BytesIO(payload)
    try:
        frame = _read(buffer, renamed, max_rows, name)
        skipped = 0
    except pd.errors.EmptyDataError as exc:
        raise DatasetValidationError(f"{name} is empty.") from exc
    except pd.errors.ParserError:
        buffer.seek(0)
        frame, skipped = _read_skipping(buffer, renamed, max_rows, name)
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(f"{name} is not UTF-8.") from exc
    if len(frame) + skipped > max_rows:
        raise DatasetValidationError(f"{name} exceeds the configured row limit of {max_rows}.")
    if frame.empty:
        if skipped:
            raise DatasetValidationError(
                f"{name} has no usable data rows. {skipped} rows did not match the header."
            )
        raise DatasetValidationError(f"{name} has a header and no data rows.")
    drop_these = [
        column
        for column in frame.columns
        if str(column).endswith("__drop") or "__dup" in str(column)
    ]
    if drop_these:
        frame = frame.drop(columns=drop_these)
    frame["source_file"] = name
    frame["source_row"] = range(len(frame))
    return frame, dropped, skipped


def _read(buffer: io.BytesIO, names: list[str], max_rows: int, name: str) -> pd.DataFrame:
    chunks: list[pd.DataFrame] = []
    seen = 0
    reader = pd.read_csv(
        buffer,
        encoding="utf-8-sig",
        header=0,
        names=names,
        low_memory=False,
        chunksize=_CHUNK_ROWS,
    )
    for chunk in reader:
        seen += len(chunk)
        if seen > max_rows:
            raise DatasetValidationError(f"{name} exceeds the configured row limit of {max_rows}.")
        chunks.append(chunk)
    if not chunks:
        return pd.DataFrame(columns=names)
    return pd.concat(chunks, ignore_index=True)


def _read_skipping(
    buffer: io.BytesIO, names: list[str], max_rows: int, name: str
) -> tuple[pd.DataFrame, int]:
    skipped = 0

    def _count(bad_line: list[str]) -> None:
        nonlocal skipped
        skipped += 1
        if skipped > max_rows:
            raise DatasetValidationError(f"{name} exceeds the configured row limit of {max_rows}.")

    try:
        frame = pd.read_csv(
            buffer,
            encoding="utf-8-sig",
            header=0,
            names=names,
            engine="python",
            on_bad_lines=_count,
        )
    except pd.errors.EmptyDataError as exc:
        raise DatasetValidationError(f"{name} is empty.") from exc
    except pd.errors.ParserError as exc:
        raise DatasetValidationError(f"{name} could not be parsed as CSV.") from exc
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(f"{name} is not UTF-8.") from exc
    if len(frame) > max_rows:
        raise DatasetValidationError(f"{name} exceeds the configured row limit of {max_rows}.")
    return frame, skipped
