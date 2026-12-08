"""Logging with a redaction filter so API keys do not land in log files.

Research events are one JSON object per line. The line carries ids and durations.
It does not carry secrets, feature maps, or retrieved flow text.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from app.core.config import Settings
from app.core.files import restrict_directory, restrict_file, use_private_umask

_INVESTIGATION_ID: ContextVar[str | None] = ContextVar("verity_investigation_id", default=None)
_EXPERIMENT_ID: ContextVar[str | None] = ContextVar("verity_experiment_id", default=None)

# Callers sometimes pass these by habit. They are dropped rather than written.
_DROPPED_FIELDS = frozenset(
    {
        "api_key",
        "artifact_path",
        "authorization",
        "body",
        "cases",
        "content",
        "csv_text",
        "database_url",
        "destination_ip",
        "evidence",
        "feature_contributions",
        "features",
        "flow",
        "headers",
        "history",
        "llm_api_key",
        "metadata",
        "password",
        "path",
        "payload",
        "prompt",
        "raw_scores",
        "records",
        "relative_path",
        "secret",
        "source_ip",
        "summary",
        "token",
    }
)

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)(api[_-]?key[\"']?\s*[:=]\s*)([^\s\"',}]+)"),
    re.compile(r"(?i)(authorization[\"']?\s*[:=]\s*bearer\s+)([^\s\"',}]+)"),
    re.compile(r"(?i)(bearer\s+)([A-Za-z0-9_\-\.]{12,})"),
    re.compile(r"([a-z][a-z0-9+\-.]*://[^:\s/]+:)([^@\s/]+)@"),
)


def redact_text(value: str) -> str:
    redacted = value
    redacted = _SECRET_PATTERNS[0].sub("[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[1].sub("[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[2].sub("[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[3].sub(r"\1[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[4].sub(r"\1[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[5].sub(r"\1[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[6].sub(r"\1[REDACTED]@", redacted)
    return redacted


class RedactingFormatter(logging.Formatter):
    """Redact the rendered line, including a traceback."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


class SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_text(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(
                redact_text(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        return True


@contextmanager
def bind_correlation(
    *,
    investigation_id: str | None = None,
    experiment_id: str | None = None,
) -> Iterator[None]:
    """Attach ids to log lines emitted inside the block."""
    tokens: list[tuple[ContextVar[str | None], object]] = []
    if investigation_id is not None:
        tokens.append((_INVESTIGATION_ID, _INVESTIGATION_ID.set(investigation_id)))
    if experiment_id is not None:
        tokens.append((_EXPERIMENT_ID, _EXPERIMENT_ID.set(experiment_id)))
    try:
        yield
    finally:
        for variable, token in reversed(tokens):
            variable.reset(token)  # type: ignore[arg-type]


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    level: int = logging.INFO,
    duration_ms: float | None = None,
    **fields: object,
) -> None:
    """Write one structured line.

    `category` is `expected` for an investigation outcome the controller
    handles, and `application_error` when the process failed. Expected
    outcomes stay at INFO or WARNING. They are not logged as errors.
    """
    payload: dict[str, object] = {"event": event}
    investigation = _INVESTIGATION_ID.get()
    experiment = _EXPERIMENT_ID.get()
    if investigation and "investigation_id" not in fields:
        payload["investigation_id"] = investigation
    if experiment and "experiment_id" not in fields:
        payload["experiment_id"] = experiment
    if duration_ms is not None:
        payload["duration_ms"] = round(float(duration_ms), 3)
    for key, value in fields.items():
        if key.lower() in _DROPPED_FIELDS:
            continue
        safe = _safe_log_value(value)
        if safe is _SKIP:
            continue
        payload[key] = safe
    logger.log(level, json.dumps(payload, sort_keys=True, separators=(",", ":")))


class _SkipType:
    pass


_SKIP = _SkipType()


def _safe_log_value(value: object) -> object:
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        if value != value or value in {float("inf"), float("-inf")}:
            return _SKIP
        return round(value, 6)
    if isinstance(value, str):
        text = redact_text(value).replace("\n", " ").replace("\r", " ")
        if len(text) > 200:
            return text[:200] + "..."
        return text
    if isinstance(value, list | tuple):
        items: list[object] = []
        for item in value[:20]:
            if isinstance(item, dict | list | tuple):
                continue
            safe = _safe_log_value(item)
            if safe is not _SKIP:
                items.append(safe)
        return items
    return _SKIP


def configure_logging(settings: Settings) -> None:
    use_private_umask()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        restrict_directory(settings.log_dir)
        log_path = Path(settings.log_dir) / "verity.log"
        file_handler = logging.FileHandler(log_path)
        restrict_file(log_path)
        handlers.append(file_handler)
    except OSError:
        logging.getLogger(__name__).warning("File logging is unavailable; using stderr only.")

    logging.basicConfig(
        level=level,
        handlers=handlers,
        force=True,
    )
    formatter = RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    redactor = SecretRedactionFilter()
    for handler in logging.getLogger().handlers:
        handler.setFormatter(formatter)
        handler.addFilter(redactor)
