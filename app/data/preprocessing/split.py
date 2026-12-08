"""Group-aware splits.

When source IPs exist, every flow from a source IP stays in one split so the
same host is not used both to fit the model and to evaluate it. Destination
hosts can still appear in more than one split. Labels are used only to
stratify groups, never as model features.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.core.constants import SPLIT_ALGORITHM_VERSION
from app.core.exceptions import DatasetValidationError


def assign_dataset_splits(
    frame: pd.DataFrame,
    *,
    seed: int,
    train_fraction: float,
    validation_fraction: float,
) -> tuple[pd.DataFrame, dict]:
    work = frame.copy()
    limitations: list[str] = []
    usable_source = False
    if "source_ip" in work.columns:
        source = work["source_ip"].astype("string")
        present = source.notna() & ~source.str.lower().isin(["", "nan", "<na>", "none"])
        usable_source = bool(present.mean() >= 0.5)
    if usable_source:
        work["group_id"] = work["source_ip"].astype("string")
        missing = (
            work["group_id"].str.lower().isin(["", "nan", "<na>", "none"]) | work["group_id"].isna()
        )
        work.loc[missing, "group_id"] = work.loc[missing, "source_row"].map(
            lambda row: f"missing-source-{row}"
        )
        strategy = "source_ip_group"
        limitations.append(
            "Flows that share a source IP stay in the same split. Destination hosts can still "
            "appear on both sides, and CICIDS2017 concentrates each attack tool on a small set "
            "of source IPs, so an entire attack type can land in one split."
        )
    else:
        strategy = "stratified_row_no_session_key"
        work["group_id"] = work["source_file"].astype(str) + ":" + work["source_row"].astype(str)
        limitations.append(
            "No usable source IP column was found. The split is stratified by row and is not "
            "session-aware. Do not report metrics from this split as a leakage-resistant "
            "CICIDS2017 result. Relational retrieval is also unavailable without IP fields."
        )
    work["group_id"] = work["group_id"].astype(str)
    work = _assign_groups(work, seed, train_fraction, validation_fraction)
    info = {
        "split_strategy": strategy,
        "split_algorithm_version": SPLIT_ALGORITHM_VERSION,
        "seed": seed,
        "train_fraction": train_fraction,
        "validation_fraction": validation_fraction,
        "test_fraction": 1.0 - train_fraction - validation_fraction,
        "split_counts": {
            str(key): int(value) for key, value in work["split"].value_counts().to_dict().items()
        },
        "group_counts": {
            split: int(work.loc[work["split"] == split, "group_id"].nunique())
            for split in ("train", "validation", "test")
        },
        "limitations": limitations,
    }
    return work, info


def _assign_groups(
    frame: pd.DataFrame,
    seed: int,
    train_fraction: float,
    validation_fraction: float,
) -> pd.DataFrame:
    group_label = frame.groupby("group_id")["label_binary"].agg(
        lambda values: "MALICIOUS" if (values == "MALICIOUS").any() else "BENIGN"
    )
    rng = np.random.default_rng(seed)
    assignment: dict[str, str] = {}
    for label in ("BENIGN", "MALICIOUS"):
        members = [str(group) for group in group_label[group_label == label].index.tolist()]
        rng.shuffle(members)
        if len(members) < 3:
            raise DatasetValidationError(
                f"Class {label} has {len(members)} source groups. At least 3 are required "
                "so train, validation, and test each receive one group."
            )
        n_validation = max(1, int(round(len(members) * validation_fraction)))
        n_test = max(1, int(round(len(members) * (1.0 - train_fraction - validation_fraction))))
        if n_validation + n_test >= len(members):
            n_validation = 1
            n_test = 1
        n_train = len(members) - n_validation - n_test
        if n_train < 1:
            raise DatasetValidationError("The split fractions leave no training groups.")
        for group in members[:n_train]:
            assignment[group] = "train"
        for group in members[n_train : n_train + n_validation]:
            assignment[group] = "validation"
        for group in members[n_train + n_validation :]:
            assignment[group] = "test"
    assigned = frame["group_id"].map(assignment)
    if assigned.isna().any():
        raise DatasetValidationError("Some rows were not assigned to a split.")
    frame = frame.copy()
    frame["split"] = assigned
    groups = {
        name: set(frame.loc[frame["split"] == name, "group_id"])
        for name in ("train", "validation", "test")
    }
    for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
        if groups[left] & groups[right]:
            raise DatasetValidationError(f"A group was assigned to both {left} and {right}.")
    return frame
