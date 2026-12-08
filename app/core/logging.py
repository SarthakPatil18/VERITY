"""Logging with a redaction filter so API keys do not land in log files."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from app.core.config import Settings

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


def configure_logging(settings: Settings) -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(Path(settings.log_dir) / "verity.log")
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
