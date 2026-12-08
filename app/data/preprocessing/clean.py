"""Replace non-finite values, map labels, and drop unusable rows.

Imputation is intentionally not done here. The training pipeline fits the
median imputer on the training split only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.core.exceptions import DatasetValidationError
from app.data.columns import make_evidence_id, normalize_label, parse_timestamp


def clean_frame(frame: pd.DataFrame, feature_names: list[str]) -> tuple[pd.DataFrame, dict]:
    work = frame.copy()
    inf_replaced = 0
    non_numeric = 0
    for column in feature_names:
        original = work[column]
        numeric = pd.to_numeric(original, errors="coerce")
        invalid = original.notna() & numeric.isna()
        non_numeric += int(invalid.sum())
        values = numeric.to_numpy(dtype=float)
        inf_mask = ~np.isfinite(values) & ~np.isnan(values)
        inf_replaced += int(inf_mask.sum())
        work[column] = numeric.mask(inf_mask, np.nan)

    label_text = work["label"].astype("string").str.strip()
    missing_label = (
        label_text.isna() | label_text.eq("") | label_text.str.lower().isin(["nan", "<na>"])
    )
    blank_rows = int((missing_label & work[feature_names].isna().all(axis=1)).sum())
    dropped_missing_label = int(missing_label.sum())
    work = work.loc[~missing_label].copy()

    mapped = [normalize_label(value) for value in work["label"].tolist()]
    work["label_binary"] = [item[0] for item in mapped]
    work["label_original"] = [item[1] for item in mapped]
    unrecognized = sorted({item[1] for item in mapped if item[2]})

    all_missing = work[feature_names].isna().all(axis=1)
    dropped_empty = int(all_missing.sum())
    work = work.loc[~all_missing].copy()

    identity = [
        column
        for column in (
            "source_ip",
            "destination_ip",
            "source_port",
            "destination_port",
            "protocol",
            "timestamp",
            "label_binary",
        )
        if column in work.columns
    ]
    duplicate_mask = work.duplicated(subset=[*identity, *feature_names], keep="first")
    dropped_duplicates = int(duplicate_mask.sum())
    work = work.loc[~duplicate_mask].copy()
    if work.empty:
        raise DatasetValidationError("No rows remained after cleaning.")

    flow_ids = (
        work["flow_id"].astype("string")
        if "flow_id" in work.columns
        else pd.Series([""] * len(work))
    )
    work["evidence_id"] = [
        make_evidence_id(str(source), int(row), "" if str(flow) in {"<NA>", "nan"} else str(flow))
        for source, row, flow in zip(work["source_file"], work["source_row"], flow_ids, strict=True)
    ]
    if "timestamp" in work.columns:
        work["timestamp_raw"] = work["timestamp"].astype("string")
        work["timestamp_parsed"] = [
            parse_timestamp(value) for value in work["timestamp_raw"].tolist()
        ]
    else:
        work["timestamp_raw"] = None
        work["timestamp_parsed"] = None

    work = work.drop(columns=["label"])
    stats = {
        "dropped_missing_label": dropped_missing_label,
        "blank_rows": blank_rows,
        "dropped_empty_feature_rows": dropped_empty,
        "dropped_duplicates": dropped_duplicates,
        "infinite_values_replaced": inf_replaced,
        "non_numeric_values_coerced": non_numeric,
        "unrecognized_labels": unrecognized,
        "clean_rows": int(len(work)),
        "class_counts": work["label_binary"].value_counts().to_dict(),
        "original_label_counts": work["label_original"].value_counts().to_dict(),
    }
    return work, stats
