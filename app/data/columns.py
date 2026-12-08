"""Column-name normalization for CICFlowMeter exports."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime

from app.core.constants import (
    COLUMN_ALIASES,
    DROPPED_DUPLICATE_COLUMNS,
    FORBIDDEN_FEATURE_KEYS,
    IDENTIFIER_COLUMNS,
    KNOWN_ATTACK_LABELS,
    TIMESTAMP_FORMATS,
)


def normalize_column_name(name: object) -> str:
    text = str(name).replace("\ufeff", "").strip().lower()
    text = text.replace("/", "_")
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return COLUMN_ALIASES.get(text, text)


def dedupe_column_names(names: list[str]) -> tuple[list[str], list[str]]:
    seen: dict[str, int] = {}
    output: list[str] = []
    dropped: list[str] = []
    for name in names:
        if name in DROPPED_DUPLICATE_COLUMNS:
            dropped.append(name)
            output.append(f"{name}__drop")
            continue
        count = seen.get(name, 0)
        if count:
            dropped.append(name)
            output.append(f"{name}__dup{count}")
        else:
            output.append(name)
        seen[name] = count + 1
    return output, dropped


def is_blocked_model_feature(name: str) -> bool:
    """True when a column is a label or a flow identifier and must not be a feature."""
    target = COLUMN_ALIASES.get(name, name)
    blocked = FORBIDDEN_FEATURE_KEYS | IDENTIFIER_COLUMNS
    return name in blocked or target in blocked


def normalize_label(value: object) -> tuple[str, str, bool]:
    """Return binary label, original text, and whether the name is unrecognized."""
    original = "" if value is None else str(value).replace("\ufeff", "").strip()
    normalized = (
        original.replace("\u00a0", " ")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\ufffd", "-")
    )
    normalized = re.sub(r"\s+", " ", normalized).strip().lower()
    if normalized == "benign":
        return "BENIGN", original, False
    recognized = normalized in KNOWN_ATTACK_LABELS
    return "MALICIOUS", original, not recognized


def parse_timestamp(value: object) -> datetime | None:
    """Parse a capture-clock timestamp.

    The returned value is naive. CICIDS2017 timestamps are coarse and have a
    reported offset versus the PCAPs, so this is not a claim that the clock was UTC.
    """
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in {"", "nan", "nat", "<na>", "none"}:
        return None
    for fmt in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def make_evidence_id(source_file: str, source_row: int, flow_id: str) -> str:
    digest = hashlib.sha256(f"{source_file}|{source_row}|{flow_id}".encode()).hexdigest()
    return digest[:24]


def file_sha256(path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
