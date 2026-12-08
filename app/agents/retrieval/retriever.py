"""Retrieval adapter used by the controller.

The adapter does not expose labels. Callers that need a label for evaluation
use EvidenceStore.label_for directly, outside this path.
"""

from __future__ import annotations

import time

from app.core.exceptions import RetrievalFailed
from app.data.evidence_store.store import EvidenceStore
from app.schemas.alert import AlertContext
from app.schemas.evidence import ActionAvailability, EvidenceRecord, RetrievalResult
from app.schemas.requery import RequeryRequest


def _result(
    records: list[EvidenceRecord],
    started: float,
    *,
    candidate_count: int | None = None,
    duplicates_suppressed: int = 0,
    truncated: bool = False,
) -> RetrievalResult:
    latency_ms = (time.perf_counter() - started) * 1000.0
    return RetrievalResult(
        records=records,
        latency_ms=latency_ms,
        candidate_count=len(records) if candidate_count is None else candidate_count,
        returned_count=len(records),
        duplicates_suppressed=duplicates_suppressed,
        truncated=truncated,
    )


def submission_evidence(alert: AlertContext) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=f"submission:{alert.alert_id}",
        dataset_id=None,
        source_file="alert_submission",
        source_row=0,
        timestamp=alert.timestamp,
        timestamp_raw=None,
        retrieval_round=0,
        retrieval_action="initial",
        retrieval_reason="Features were submitted with the alert. This is not a dataset retrieval.",
        relationship="alert_flow",
        source_ip=alert.source_ip,
        destination_ip=alert.destination_ip,
        source_port=alert.source_port,
        destination_port=alert.destination_port,
        protocol=alert.protocol,
        features=alert.features,
    )


class DatasetEvidenceRetriever:
    def __init__(
        self,
        store: EvidenceStore | None,
        *,
        max_records: int = 50,
        oracle_max_records: int = 200,
    ) -> None:
        self._store = store
        self._max_records = max_records
        self._oracle_max_records = oracle_max_records

    def initial(self, alert: AlertContext) -> RetrievalResult:
        started = time.perf_counter()
        if self._store is None or alert.evidence_id is None:
            return _result([submission_evidence(alert)], started)
        flow = self._store.anchor(alert)
        if flow is None:
            raise RetrievalFailed(
                f"Alert flow {alert.evidence_id} is not in the evidence store for this split."
            )
        record = self._store.public_record(
            flow,
            retrieval_round=0,
            retrieval_action="initial",
            retrieval_reason="The alert is this flow record.",
            relationship="alert_flow",
        )
        return _result([record], started)

    def available_actions(
        self, alert: AlertContext, exclude_ids: set[str]
    ) -> list[ActionAvailability]:
        if self._store is None or alert.evidence_id is None:
            return []
        return self._store.availability(alert, exclude_ids)

    def additional(
        self,
        alert: AlertContext,
        request: RequeryRequest,
        exclude_ids: set[str],
        retrieval_round: int,
    ) -> RetrievalResult:
        started = time.perf_counter()
        if self._store is None:
            return _result([], started, candidate_count=0)
        records, fresh_count, suppressed, truncated = self._store.retrieve(
            alert,
            request.action,
            exclude_ids,
            limit=min(request.max_records, self._max_records),
            retrieval_round=retrieval_round,
            retrieval_reason=request.reason,
        )
        return _result(
            records,
            started,
            candidate_count=fresh_count,
            duplicates_suppressed=suppressed,
            truncated=truncated,
        )

    def neighborhood(self, alert: AlertContext, exclude_ids: set[str]) -> RetrievalResult:
        """Oracle retrieval: every permitted relationship, still without labels."""
        started = time.perf_counter()
        if self._store is None or alert.evidence_id is None:
            return _result([], started, candidate_count=0)
        actions = (
            "same_source_ip",
            "same_destination_ip",
            "same_conversation",
            "temporal_neighborhood",
        )
        collected: list[EvidenceRecord] = []
        seen = set(exclude_ids)
        suppressed = 0
        truncated = False
        candidate_total = 0
        for action in actions:
            records, fresh_count, action_suppressed, action_truncated = self._store.retrieve(
                alert,
                action,
                seen,
                limit=self._oracle_max_records,
                retrieval_round=0,
                retrieval_reason="Oracle neighborhood retrieval for this relationship.",
                relationship=action,
                retrieval_action="oracle_neighborhood",
            )
            candidate_total += fresh_count
            suppressed += action_suppressed
            truncated = truncated or action_truncated
            for record in records:
                if record.evidence_id in seen:
                    continue
                seen.add(record.evidence_id)
                collected.append(record)
                if len(collected) >= self._oracle_max_records:
                    truncated = True
                    break
            if len(collected) >= self._oracle_max_records:
                break
        return _result(
            collected,
            started,
            candidate_count=candidate_total,
            duplicates_suppressed=suppressed,
            truncated=truncated,
        )
