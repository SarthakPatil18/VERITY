"""Build and protect the verdict payload.

Explanation code is not allowed to replace these fields. `restore_verdict`
puts them back if a later step changes the in-memory record.
"""

from __future__ import annotations

from app.schemas.investigation import InvestigationRecord
from app.schemas.verdict import VERDICT_FIELDS


def verdict_snapshot(record: InvestigationRecord) -> dict:
    return {field: getattr(record, field) for field in VERDICT_FIELDS}


def restore_verdict(record: InvestigationRecord, snapshot: dict) -> InvestigationRecord:
    if verdict_snapshot(record) == snapshot:
        return record
    return record.model_copy(update=snapshot)
