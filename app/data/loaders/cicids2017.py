"""Load CICIDS2017 flow CSVs. Both the flow export and the ML-only CSV are accepted."""

from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd

from app.core.exceptions import DatasetValidationError
from app.core.security import assert_total_size
from app.data.columns import dedupe_column_names, normalize_column_name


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


def load_csv_files(paths: list[Path], max_bytes: int) -> tuple[pd.DataFrame, list[str], int]:
    """Return the concatenated frame, dropped duplicate columns, and skipped row count.

    A row whose field count does not match the header is skipped and counted.
    It is not repaired. `source_row` is the index among parsed rows.
    """
    assert_total_size(paths, max_bytes)
    frames: list[pd.DataFrame] = []
    dropped_columns: list[str] = []
    corrupt_rows = 0
    for path in paths:
        frame, dropped, skipped = _load_one(path)
        dropped_columns.extend(dropped)
        corrupt_rows += skipped
        frames.append(frame)
    if not frames:
        raise DatasetValidationError("No rows were loaded.")
    return pd.concat(frames, ignore_index=True), sorted(set(dropped_columns)), corrupt_rows


def _header_names(path: Path) -> tuple[list[str], list[str]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle), None)
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(f"{path.name} is not UTF-8.") from exc
    except OSError as exc:
        raise DatasetValidationError(f"{path.name} could not be read.") from exc
    if header is None:
        raise DatasetValidationError(f"{path.name} is empty.")
    if not any(cell.strip() for cell in header):
        raise DatasetValidationError(f"{path.name} has no header.")
    normalized = [normalize_column_name(cell) for cell in header]
    if any(not name for name in normalized):
        raise DatasetValidationError(f"{path.name} has an empty column name.")
    return dedupe_column_names(normalized)


def _load_one(path: Path) -> tuple[pd.DataFrame, list[str], int]:
    renamed, dropped = _header_names(path)
    try:
        frame = _read(path, renamed)
        skipped = 0
    except pd.errors.EmptyDataError as exc:
        raise DatasetValidationError(f"{path.name} is empty.") from exc
    except pd.errors.ParserError:
        frame, skipped = _read_skipping(path, renamed)
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(f"{path.name} is not UTF-8.") from exc
    if frame.empty:
        if skipped:
            raise DatasetValidationError(
                f"{path.name} has no usable data rows. {skipped} rows did not match the header."
            )
        raise DatasetValidationError(f"{path.name} has a header and no data rows.")
    drop_these = [
        column
        for column in frame.columns
        if str(column).endswith("__drop") or "__dup" in str(column)
    ]
    if drop_these:
        frame = frame.drop(columns=drop_these)
    frame["source_file"] = path.name
    frame["source_row"] = range(len(frame))
    return frame, dropped, skipped


def _read(path: Path, names: list[str]) -> pd.DataFrame:
    return pd.read_csv(
        path,
        encoding="utf-8-sig",
        header=0,
        names=names,
        low_memory=False,
    )


def _read_skipping(path: Path, names: list[str]) -> tuple[pd.DataFrame, int]:
    skipped = 0

    def _count(bad_line: list[str]) -> None:
        nonlocal skipped
        skipped += 1
        return None

    try:
        frame = pd.read_csv(
            path,
            encoding="utf-8-sig",
            header=0,
            names=names,
            engine="python",
            on_bad_lines=_count,
        )
    except pd.errors.EmptyDataError as exc:
        raise DatasetValidationError(f"{path.name} is empty.") from exc
    except pd.errors.ParserError as exc:
        raise DatasetValidationError(f"{path.name} could not be parsed as CSV.") from exc
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(f"{path.name} is not UTF-8.") from exc
    return frame, skipped
