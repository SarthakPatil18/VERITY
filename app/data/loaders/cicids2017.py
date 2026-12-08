"""Load CICIDS2017 flow CSVs. Both the flow export and the ML-only CSV are accepted."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.core.exceptions import DatasetValidationError
from app.core.security import assert_total_size
from app.data.columns import dedupe_column_names, normalize_column_name


def discover_csv_files(path: Path) -> list[Path]:
    if path.is_file():
        if path.suffix.lower() != ".csv":
            raise DatasetValidationError(f"{path.name} is not a CSV file.")
        return [path]
    if not path.is_dir():
        raise DatasetValidationError("Dataset path does not exist inside the data directory.")
    files = sorted(item for item in path.rglob("*.csv") if item.is_file())
    if not files:
        raise DatasetValidationError(f"No CSV files found under {path.name}.")
    return files


def load_csv_files(paths: list[Path], max_bytes: int) -> tuple[pd.DataFrame, list[str]]:
    assert_total_size(paths, max_bytes)
    frames: list[pd.DataFrame] = []
    dropped_columns: list[str] = []
    for path in paths:
        frame = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
        normalized = [normalize_column_name(column) for column in frame.columns]
        renamed, dropped = dedupe_column_names(normalized)
        frame.columns = renamed
        drop_these = [
            column for column in frame.columns if column.endswith("__drop") or "__dup" in column
        ]
        if drop_these:
            frame = frame.drop(columns=drop_these)
            dropped_columns.extend(dropped)
        frame["source_file"] = path.name
        frame["source_row"] = range(len(frame))
        frames.append(frame)
    if not frames:
        raise DatasetValidationError("No rows were loaded.")
    return pd.concat(frames, ignore_index=True), sorted(set(dropped_columns))
