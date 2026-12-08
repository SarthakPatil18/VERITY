"""Retrieve flows by relationships that CICFlowMeter actually records.

Supported relationships are the alert flow itself, other flows from the same
source IP, other flows to the same destination IP, the same source-destination
pair, and a time window around flows that already share an endpoint. Nothing
is synthesized.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

import pandas as pd

from app.schemas.alert import AlertContext
from app.schemas.evidence import ActionAvailability, EvidenceRecord


@dataclass
class FlowRow:
    evidence_id: str
    dataset_id: str
    source_file: str
    source_row: int
    split: str | None
    timestamp: datetime | None
    timestamp_raw: str | None
    source_ip: str | None
    destination_ip: str | None
    source_port: int | None
    destination_port: int | None
    protocol: int | None
    features: dict[str, float | None]
    label_binary: str
    label_original: str


def _optional_str(value: object) -> str | None:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    text = str(value).strip()
    if text.lower() in {"", "nan", "<na>", "none"}:
        return None
    return text


def _optional_int(value: object) -> int | None:
    number = _optional_float(value)
    if number is None:
        return None
    return int(number)


def _optional_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    number: float
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return None
    else:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


class EvidenceStore:
    def __init__(
        self,
        frame: pd.DataFrame,
        feature_names: list[str],
        *,
        dataset_id: str,
        split: str | None = None,
        max_records: int = 50,
        temporal_window_seconds: int = 300,
    ) -> None:
        self.dataset_id = dataset_id
        self.feature_names = list(feature_names)
        self.max_records = max_records
        self.temporal_window = timedelta(seconds=temporal_window_seconds)
        self.malformed_rows = 0
        self._rows: dict[str, FlowRow] = {}
        view = frame if split is None else frame.loc[frame["split"] == split]
        for record in view.to_dict(orient="records"):
            flow = self._parse(record)
            if flow is None:
                self.malformed_rows += 1
                continue
            self._rows[flow.evidence_id] = flow
        self._by_source: dict[str, list[str]] = {}
        self._by_destination: dict[str, list[str]] = {}
        self._by_pair: dict[tuple[str, str], list[str]] = {}
        self._timed: list[tuple[datetime, str]] = []
        for flow in self._rows.values():
            if flow.source_ip:
                self._by_source.setdefault(flow.source_ip, []).append(flow.evidence_id)
            if flow.destination_ip:
                self._by_destination.setdefault(flow.destination_ip, []).append(flow.evidence_id)
            if flow.source_ip and flow.destination_ip:
                self._by_pair.setdefault((flow.source_ip, flow.destination_ip), []).append(
                    flow.evidence_id
                )
            if flow.timestamp is not None:
                self._timed.append((flow.timestamp, flow.evidence_id))
        self._timed.sort(key=lambda item: (item[0], item[1]))

    def _parse(self, record: dict) -> FlowRow | None:
        evidence_id = record.get("evidence_id")
        if not isinstance(evidence_id, str) or not evidence_id:
            return None
        features = {name: _optional_float(record.get(name)) for name in self.feature_names}
        timestamp = record.get("timestamp_parsed")
        if timestamp is not None and not isinstance(timestamp, datetime):
            timestamp = None
        return FlowRow(
            evidence_id=evidence_id,
            dataset_id=self.dataset_id,
            source_file=str(record.get("source_file") or "unknown"),
            source_row=int(record.get("source_row") or 0),
            split=_optional_str(record.get("split")),
            timestamp=timestamp,
            timestamp_raw=_optional_str(record.get("timestamp_raw")),
            source_ip=_optional_str(record.get("source_ip")),
            destination_ip=_optional_str(record.get("destination_ip")),
            source_port=_optional_int(record.get("source_port")),
            destination_port=_optional_int(record.get("destination_port")),
            protocol=_optional_int(record.get("protocol")),
            features=features,
            label_binary=str(record.get("label_binary") or ""),
            label_original=str(record.get("label_original") or ""),
        )

    def __len__(self) -> int:
        return len(self._rows)

    def get_flow(self, evidence_id: str) -> FlowRow | None:
        return self._rows.get(evidence_id)

    def label_for(self, evidence_id: str) -> tuple[str, str] | None:
        flow = self._rows.get(evidence_id)
        if flow is None or not flow.label_binary:
            return None
        return flow.label_binary, flow.label_original

    def public_record(
        self,
        flow: FlowRow,
        *,
        retrieval_round: int,
        retrieval_action: str,
        retrieval_reason: str,
        relationship: str,
    ) -> EvidenceRecord:
        return EvidenceRecord(
            evidence_id=flow.evidence_id,
            dataset_id=flow.dataset_id,
            source_file=flow.source_file,
            source_row=flow.source_row,
            timestamp=flow.timestamp,
            timestamp_raw=flow.timestamp_raw,
            retrieval_round=retrieval_round,
            retrieval_action=retrieval_action,  # type: ignore[arg-type]
            retrieval_reason=retrieval_reason,
            relationship=relationship,  # type: ignore[arg-type]
            source_ip=flow.source_ip,
            destination_ip=flow.destination_ip,
            source_port=flow.source_port,
            destination_port=flow.destination_port,
            protocol=flow.protocol,
            features=flow.features,
        )

    def anchor(self, alert: AlertContext) -> FlowRow | None:
        if alert.evidence_id is None:
            return None
        return self._rows.get(alert.evidence_id)

    def candidate_ids(self, alert: AlertContext, action: str, exclude_ids: set[str]) -> list[str]:
        flow = self.anchor(alert)
        if flow is None:
            return []
        if action == "same_source_ip":
            ids = self._by_source.get(flow.source_ip or "", [])
        elif action == "same_destination_ip":
            ids = self._by_destination.get(flow.destination_ip or "", [])
        elif action == "same_conversation":
            if not flow.source_ip or not flow.destination_ip:
                return []
            ids = self._by_pair.get((flow.source_ip, flow.destination_ip), [])
        elif action == "temporal_neighborhood":
            ids = self._temporal_ids(flow)
        else:
            return []
        return [item for item in ids if item != flow.evidence_id and item not in exclude_ids]

    def _temporal_ids(self, flow: FlowRow) -> list[str]:
        if flow.timestamp is None:
            return []
        matched: list[str] = []
        for timestamp, evidence_id in self._timed:
            if abs(timestamp - flow.timestamp) > self.temporal_window:
                continue
            other = self._rows[evidence_id]
            shares_endpoint = (flow.source_ip and other.source_ip == flow.source_ip) or (
                flow.destination_ip and other.destination_ip == flow.destination_ip
            )
            if shares_endpoint:
                matched.append(evidence_id)
        return matched

    def availability(self, alert: AlertContext, exclude_ids: set[str]) -> list[ActionAvailability]:
        gaps = {
            "same_source_ip": "source_context",
            "same_destination_ip": "destination_context",
            "same_conversation": "conversation_context",
            "temporal_neighborhood": "temporal_context",
        }
        return [
            ActionAvailability(
                action=action,  # type: ignore[arg-type]
                candidate_count=len(self.candidate_ids(alert, action, exclude_ids)),
                information_gap=gap,
            )
            for action, gap in gaps.items()
        ]

    def retrieve(
        self,
        alert: AlertContext,
        action: str,
        exclude_ids: set[str],
        *,
        limit: int,
        retrieval_round: int,
        retrieval_reason: str,
        relationship: str | None = None,
        retrieval_action: str | None = None,
    ) -> tuple[list[EvidenceRecord], int, int, bool]:
        ids = self.candidate_ids(alert, action, set())
        suppressed = sum(1 for item in ids if item in exclude_ids)
        fresh = [item for item in ids if item not in exclude_ids]
        fresh.sort()
        truncated = len(fresh) > limit
        chosen = fresh[:limit]
        relation = relationship or action
        action_name = retrieval_action or action
        records = [
            self.public_record(
                self._rows[item],
                retrieval_round=retrieval_round,
                retrieval_action=action_name,
                retrieval_reason=retrieval_reason,
                relationship=relation,
            )
            for item in chosen
        ]
        return records, len(fresh), suppressed, truncated
