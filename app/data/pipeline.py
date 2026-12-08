"""Prepare a CICIDS2017 CSV into a frame the trainer and evidence store share."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.core.constants import ABSOLUTE_MAX_DATASET_ROWS
from app.data.columns import file_sha256
from app.data.loaders.cicids2017 import discover_csv_files, load_csv_files
from app.data.preprocessing.clean import clean_frame
from app.data.preprocessing.split import assign_dataset_splits
from app.data.validation.schema import missing_value_report, validate_columns


@dataclass
class PreparedDataset:
    frame: pd.DataFrame
    metadata: dict
    content_hash: str


def prepare_cicids2017(
    path: Path,
    *,
    seed: int,
    train_fraction: float,
    validation_fraction: float,
    max_bytes: int,
    max_rows: int | None = None,
) -> PreparedDataset:
    files = discover_csv_files(path)
    raw, dropped_columns, corrupt_rows = load_csv_files(
        files,
        max_bytes,
        ABSOLUTE_MAX_DATASET_ROWS if max_rows is None else max_rows,
    )
    schema = validate_columns(raw)
    if schema["unknown_columns"]:
        raw = raw.drop(columns=list(schema["unknown_columns"]))
    feature_names = list(schema["numeric_features"])
    missing = missing_value_report(raw, feature_names)
    cleaned, clean_stats = clean_frame(raw, feature_names)
    clean_stats["corrupt_rows_skipped"] = corrupt_rows
    split_frame, split_info = assign_dataset_splits(
        cleaned,
        seed=seed,
        train_fraction=train_fraction,
        validation_fraction=validation_fraction,
    )
    file_records: list[dict[str, str | int]] = [
        {"name": item.name, "sha256": file_sha256(item), "bytes": item.stat().st_size}
        for item in files
    ]
    content_hash = hashlib.sha256(
        "".join(str(item["sha256"]) for item in file_records).encode()
    ).hexdigest()
    warnings = list(schema["warnings"])
    if dropped_columns:
        warnings.append(
            "Dropped duplicate CICFlowMeter columns: " + ", ".join(dropped_columns) + "."
        )
    if clean_stats["unrecognized_labels"]:
        warnings.append(
            "Labels outside the published CICIDS2017 names were mapped to MALICIOUS and kept: "
            + ", ".join(clean_stats["unrecognized_labels"])
            + "."
        )
    if corrupt_rows:
        warnings.append(
            f"Skipped {corrupt_rows} CSV rows whose field count did not match the header."
        )
    if clean_stats["non_numeric_values_coerced"]:
        warnings.append(
            "Non-numeric feature cells were coerced to missing values and counted. "
            "They are imputed later from the training split only."
        )
    malicious = int(clean_stats["class_counts"].get("MALICIOUS", 0))
    benign = int(clean_stats["class_counts"].get("BENIGN", 0))
    metadata = {
        "dataset": "CICIDS2017",
        "citation": (
            "Iman Sharafaldin, Arash Habibi Lashkari, and Ali A. Ghorbani, "
            "Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic "
            "Characterization, ICISSP 2018."
        ),
        "files": file_records,
        "content_hash": content_hash,
        "raw_rows": schema["raw_rows"],
        "numeric_features": feature_names,
        "identity_columns": schema["identity_columns"],
        "unknown_columns": schema["unknown_columns"],
        "missing_values": missing,
        "cleaning": clean_stats,
        "class_counts": {key: int(value) for key, value in clean_stats["class_counts"].items()},
        "original_label_counts": {
            str(key): int(value) for key, value in clean_stats["original_label_counts"].items()
        },
        "class_balance": {
            "benign": benign,
            "malicious": malicious,
            "malicious_fraction": malicious / (benign + malicious)
            if (benign + malicious)
            else None,
        },
        "split": split_info,
        "warnings": warnings,
        "limitations": [
            *split_info["limitations"],
            "Timestamps in the public CSV are minute-scale capture-clock values and are not treated as verified UTC.",
            "The binary target maps every label other than BENIGN to MALICIOUS. The original label is kept for audit and is not a model feature.",
            "Identifier columns (flow id, IPs, source port, timestamp) are excluded from the model matrix.",
            "Unexpected columns are recorded and dropped. They are not model features.",
            "Rows whose field count does not match the header are skipped and counted, not repaired.",
            "Non-numeric feature cells become missing values and are counted.",
            "Median imputation and scaling are fit later, on the training split only.",
        ],
        "positive_class": "MALICIOUS",
        "negative_class": "BENIGN",
    }
    return PreparedDataset(frame=split_frame, metadata=metadata, content_hash=content_hash)
