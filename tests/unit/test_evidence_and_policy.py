"""Evidence relationships and the rule-based stopping policy."""

from __future__ import annotations

from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
from app.agents.retrieval.retriever import DatasetEvidenceRetriever
from app.data.evidence_store.store import EvidenceStore
from app.schemas.alert import AlertContext
from app.schemas.evidence import ActionAvailability, EvidenceRecord
from app.schemas.prediction import PredictionResult
from tests.fixtures.synthetic import requery_topology


def _alert() -> AlertContext:
    return AlertContext(
        alert_id="a",
        dataset_id="d",
        evidence_id="alert",
        features={"flow_duration": 10.0, "total_fwd_packets": 1000.0},
        source_ip="10.0.0.8",
        destination_ip="10.0.0.1",
        split="test",
    )


def _prediction(confidence: float, calibrated: bool = True) -> PredictionResult:
    return PredictionResult(
        model_name="logistic_baseline",
        model_version="1.test",
        predicted_label="MALICIOUS",
        raw_scores={"BENIGN": 0.4, "MALICIOUS": 0.6},
        calibrated_confidence=confidence if calibrated else None,
        calibrated_probabilities={"BENIGN": 1 - confidence, "MALICIOUS": confidence}
        if calibrated
        else None,
        is_calibrated=calibrated,
        feature_contributions={"total_fwd_packets": 1.5, "flow_duration": -0.2},
    )


def test_store_returns_real_relationships_without_labels() -> None:
    store = EvidenceStore(
        requery_topology(),
        ["flow_duration", "total_fwd_packets"],
        dataset_id="d",
        split=None,
    )
    retriever = DatasetEvidenceRetriever(store)
    alert = _alert()
    initial = retriever.initial(alert)
    assert [item.evidence_id for item in initial.records] == ["alert"]
    assert "label_binary" not in initial.records[0].model_dump()
    source = retriever.additional(
        alert,
        __import__("app.schemas.requery", fromlist=["RequeryRequest"]).RequeryRequest(
            action="same_source_ip",
            information_gap="source_context",
            reason="test",
        ),
        {"alert"},
        1,
    )
    assert [item.evidence_id for item in source.records] == ["source-peer"]
    destination = store.candidate_ids(alert, "same_destination_ip", {"alert"})
    assert destination == ["dest-peer"]
    conversation = store.candidate_ids(alert, "same_conversation", set())
    assert conversation == []
    again = retriever.additional(
        alert,
        __import__("app.schemas.requery", fromlist=["RequeryRequest"]).RequeryRequest(
            action="same_source_ip",
            information_gap="source_context",
            reason="test",
        ),
        {"alert", "source-peer"},
        2,
    )
    assert again.records == []
    assert again.duplicates_suppressed == 1
    assert store.label_for("alert") == ("MALICIOUS", "DoS Hulk")


def test_policy_separates_confidence_from_evidence() -> None:
    policy = RequeryPolicy(PolicyConfig())
    evidence = [
        EvidenceRecord(
            evidence_id="alert",
            source_file="synthetic.csv",
            source_row=0,
            retrieval_round=0,
            retrieval_action="initial",
            retrieval_reason="alert",
            relationship="alert_flow",
            features={"flow_duration": 1.0},
        )
    ]
    available = [
        ActionAvailability(
            action="same_source_ip", candidate_count=2, information_gap="source_context"
        ),
        ActionAvailability(
            action="same_destination_ip", candidate_count=1, information_gap="destination_context"
        ),
    ]
    high = policy.decide(
        prediction=_prediction(0.95),
        evidence=evidence,
        availability=available,
        attempted=[],
        rounds_used=0,
        max_rounds=2,
        requery_enabled=True,
    )
    assert high.kind == "FINALIZE"
    assert high.action is None
    low = policy.decide(
        prediction=_prediction(0.2),
        evidence=evidence,
        availability=available,
        attempted=[],
        rounds_used=0,
        max_rounds=2,
        requery_enabled=True,
    )
    assert low.kind == "NEEDS_REVIEW"
    assert low.reason == "low_calibrated_confidence"
    uncalibrated = policy.decide(
        prediction=_prediction(0.7, calibrated=False),
        evidence=evidence,
        availability=available,
        attempted=[],
        rounds_used=0,
        max_rounds=2,
        requery_enabled=True,
    )
    assert uncalibrated.reason == "uncalibrated_score"
    borderline = policy.decide(
        prediction=_prediction(0.7),
        evidence=evidence,
        availability=available,
        attempted=[],
        rounds_used=0,
        max_rounds=2,
        requery_enabled=True,
    )
    assert borderline.kind == "REQUERY"
    assert borderline.action == "same_source_ip"
    unavailable = [
        ActionAvailability(
            action="same_source_ip", candidate_count=0, information_gap="source_context"
        ),
        ActionAvailability(
            action="same_destination_ip", candidate_count=0, information_gap="destination_context"
        ),
    ]
    resolved = policy.decide(
        prediction=_prediction(0.7),
        evidence=evidence,
        availability=unavailable,
        attempted=[],
        rounds_used=0,
        max_rounds=2,
        requery_enabled=True,
    )
    assert resolved.kind == "FINALIZE"
    assert resolved.reason == "borderline_context_resolved"
