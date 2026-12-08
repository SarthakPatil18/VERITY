"""Validate that a frame can be used without inventing columns."""

from __future__ import annotations

import pandas as pd

from app.core.constants import IDENTIFIER_COLUMNS, KNOWN_NUMERIC_FEATURES
from app.core.exceptions import DatasetValidationError

INTERNAL_COLUMNS = {"source_file", "source_row", "label"}


def validate_columns(frame: pd.DataFrame) -> dict:
    columns = list(frame.columns)
    if "label" not in columns:
        raise DatasetValidationError(
            "The file has no Label column. CICIDS2017 flow exports and MachineLearningCSV both include one.",
            report={"columns": columns},
        )
    numeric = [name for name in KNOWN_NUMERIC_FEATURES if name in columns]
    if not numeric:
        raise DatasetValidationError(
            "None of the known CICFlowMeter numeric features are present.",
            report={"columns": columns},
        )
    identity = [
        name
        for name in ("flow_id", "source_ip", "source_port", "destination_ip", "timestamp")
        if name in columns
    ]
    known = (
        set(KNOWN_NUMERIC_FEATURES)
        | IDENTIFIER_COLUMNS
        | INTERNAL_COLUMNS
        | {"destination_port", "protocol"}
    )
    unknown = [name for name in columns if name not in known]
    warnings: list[str] = []
    if "source_ip" not in columns or "destination_ip" not in columns:
        warnings.append(
            "Source IP or Destination IP is absent. Relational evidence retrieval is unavailable. "
            "The MachineLearningCSV distribution omits these fields; use GeneratedLabelledFlows for retrieval experiments."
        )
    if unknown:
        warnings.append("Dropped unexpected columns: " + ", ".join(unknown) + ".")
    return {
        "numeric_features": numeric,
        "identity_columns": identity,
        "unknown_columns": unknown,
        "warnings": warnings,
        "raw_rows": int(len(frame)),
    }


def missing_value_report(
    frame: pd.DataFrame, columns: list[str]
) -> dict[str, dict[str, float | int]]:
    rows = len(frame)
    report: dict[str, dict[str, float | int]] = {}
    for column in columns:
        count = int(frame[column].isna().sum())
        if count:
            report[column] = {
                "count": count,
                "fraction": (count / rows) if rows else 0.0,
            }
    return report
