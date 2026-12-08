"""Path checks, untrusted-text handling, and label-key rejection."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from app.core.constants import FORBIDDEN_FEATURE_KEYS
from app.core.exceptions import AlertValidationError, DatasetValidationError

# Case and interior whitespace do not let a field close the evidence block.
_EVIDENCE_DELIMITER = re.compile(r"<\s*/?\s*untrusted_evidence\s*>", re.IGNORECASE)


def resolve_under_root(root: Path, relative: str) -> Path:
    """Resolve `relative` and require it to stay inside `root`."""
    if not relative or not relative.strip() or "\x00" in relative:
        raise DatasetValidationError("A dataset path is required.")
    raw = Path(relative)
    if raw.is_absolute() or ".." in raw.parts:
        raise DatasetValidationError(
            "Dataset path must be a relative path inside the configured data directory."
        )
    root_resolved = root.resolve()
    candidate = (root_resolved / raw).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise DatasetValidationError("Dataset path must stay inside the configured data directory.")
    return candidate


def assert_under_root(root: Path, candidate: Path) -> Path:
    root_resolved = root.resolve()
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root_resolved):
        raise DatasetValidationError("Refusing to read a path outside the artifact directory.")
    return resolved


def assert_total_size(paths: list[Path], max_bytes: int) -> None:
    total = 0
    for path in paths:
        total += path.stat().st_size
        if total > max_bytes:
            raise DatasetValidationError(
                f"Dataset files exceed the configured limit of {max_bytes} bytes."
            )


def reject_forbidden_feature_keys(features: Mapping[str, object] | None) -> None:
    if not features:
        return
    found = sorted(key for key in features if key.lower() in FORBIDDEN_FEATURE_KEYS)
    if found:
        raise AlertValidationError(
            "Ground-truth fields are not accepted in alert features: " + ", ".join(found) + "."
        )


def sanitize_untrusted_text(value: object, limit: int = 300) -> str:
    """Make a dataset string safe to place inside an explanation prompt.

    Retrieved logs are data. Control characters and evidence-block delimiters
    are removed so a flow field cannot break out of the data block. The match
    ignores case and whitespace inside the tag.
    """
    text = "" if value is None else str(value)
    cleaned = []
    for char in text:
        if char in "\n\t" or ord(char) >= 32:
            cleaned.append(char)
    flattened = _EVIDENCE_DELIMITER.sub("[removed]", "".join(cleaned))
    if len(flattened) > limit:
        return flattened[:limit] + "..."
    return flattened
