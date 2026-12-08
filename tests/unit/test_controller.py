"""Investigation controller transitions, including the two-round cap."""

from __future__ import annotations

import pytest

from app.agents.explanation.generator import ExplanationGenerator
from app.agents.pattern_matching.matcher import PatternMatcher
from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
from app.core.exceptions import (
    AlertValidationError,
    ExplanationError,
    InvestigationStateError,
    ModelNotReadyError,
    RetrievalFailed,
)
from app.integrations.llm.template import TemplateExplanationProvider
from app.schemas.alert import AlertContext
from app.schemas.evidence import ActionAvailability, EvidenceRecord, RetrievalResult
from app.schemas.investigation import EvidenceSufficiency, InvestigationDecision
from app.schemas.prediction import PredictionResult
from app.services.investigation_controller import (
    ControllerRequest,
    InvestigationController,
    can_transition,
)


class MemoryRepo:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.saved = {}

    def start(
        self, investigation_id, alert_id, condition, started_at, model_id, dataset_id
    ) -> None:
        self.events.append("start")

    def save_verdict(self, record) -> None:
        self.events.append("verdict")
        self.saved[record.investigation_id] = record.model_copy(deep=True)

    def save_explanation(self, investigation_id, explanation, provider) -> None:
        self.events.append("explanation")

    def save_explanation_error(self, investigation_id, message) -> None:
        self.events.append("explanation_error")

    def mark_completed(self, investigation_id, ended_at, duration_ms, history) -> None:
        self.events.append("completed")

    def mark_interrupted(self, investigation_id) -> None:
        self.events.append("interrupted")


class Predictor:
    def __init__(
        self, result: PredictionResult | None = None, error: Exception | None = None
    ) -> None:
        self.result = result
        self.error = error

    def predict(self, features):
        if self.error:
            raise self.error
        return self.result


class Retriever:
    def __init__(
        self,
        actions: dict[str, list[EvidenceRecord]],
        fail: set[str] | None = None,
        empty: set[str] | None = None,
    ) -> None:
        self.actions = actions
        self.fail = fail or set()
        self.empty = empty or set()
        self.initial_calls = 0
        self.additional_calls = 0

    def initial(self, alert: AlertContext) -> RetrievalResult:
        self.initial_calls += 1
        if "initial" in self.fail:
            raise RetrievalFailed("initial retrieval failed")
        return RetrievalResult(
            records=[_evidence("alert", "alert_flow", "initial")],
            latency_ms=1.0,
            candidate_count=1,
            returned_count=1,
        )

    def available_actions(self, alert, exclude_ids: set[str]) -> list[ActionAvailability]:
        rows = []
        for action, records in self.actions.items():
            count = (
                0
                if action in self.empty
                else sum(1 for item in records if item.evidence_id not in exclude_ids)
            )
            rows.append(
                ActionAvailability(action=action, candidate_count=count, information_gap=action)
            )  # type: ignore[arg-type]
        return rows

    def additional(self, alert, request, exclude_ids, retrieval_round: int) -> RetrievalResult:
        self.additional_calls += 1
        if request.action in self.fail:
            raise RetrievalFailed("additional retrieval failed")
        if request.action in self.empty:
            return RetrievalResult(records=[], latency_ms=1.0, candidate_count=0, returned_count=0)
        records = [
            item.model_copy(
                update={
                    "retrieval_round": retrieval_round,
                    "retrieval_action": request.action,
                    "relationship": request.action,
                }
            )
            for item in self.actions.get(request.action, [])
            if item.evidence_id not in exclude_ids
        ]
        return RetrievalResult(
            records=records,
            latency_ms=2.0,
            candidate_count=len(records),
            returned_count=len(records),
        )

    def neighborhood(self, alert, exclude_ids: set[str]) -> RetrievalResult:
        if "oracle" in self.fail:
            raise RetrievalFailed("oracle retrieval failed")
        records = []
        for action, items in self.actions.items():
            for item in items:
                if item.evidence_id not in exclude_ids:
                    records.append(
                        item.model_copy(
                            update={
                                "relationship": action,
                                "retrieval_action": "oracle_neighborhood",
                            }
                        )
                    )
        return RetrievalResult(
            records=records,
            latency_ms=3.0,
            candidate_count=len(records),
            returned_count=len(records),
        )


class ScriptedPolicy:
    def __init__(self, actions: list[str]) -> None:
        self.actions = actions
        self.calls = 0

    def decide(self, **kwargs) -> InvestigationDecision:
        action = self.actions[min(self.calls, len(self.actions) - 1)]
        self.calls += 1
        return InvestigationDecision(
            kind="REQUERY",
            reason="scripted",
            action=action,
            information_gap=action,
            sufficiency=_sufficiency(),
        )


def _evidence(
    evidence_id: str,
    relationship: str,
    action: str,
    *,
    source_ip: str | None = "10.0.0.8",
    destination_ip: str | None = "10.0.0.1",
) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=evidence_id,
        source_file="synthetic.csv",
        source_row=1,
        retrieval_round=0,
        retrieval_action=action,  # type: ignore[arg-type]
        retrieval_reason="test",
        relationship=relationship,  # type: ignore[arg-type]
        source_ip=source_ip,
        destination_ip=destination_ip,
        features={"total_fwd_packets": 1.0},
    )


def _sufficiency() -> EvidenceSufficiency:
    return EvidenceSufficiency(
        has_alert_flow=True,
        source_context="open",
        destination_context="open",
        evidence_count=1,
        gaps=["same_source_ip"],
    )


def _prediction(confidence: float) -> PredictionResult:
    return PredictionResult(
        model_name="logistic_baseline",
        model_version="1.test",
        predicted_label="MALICIOUS",
        raw_scores={"BENIGN": 1 - confidence, "MALICIOUS": confidence},
        calibrated_confidence=confidence,
        calibrated_probabilities={"BENIGN": 1 - confidence, "MALICIOUS": confidence},
        is_calibrated=True,
        feature_contributions={"total_fwd_packets": 2.0},
    )


def _alert(
    *,
    source_ip: str | None = "10.0.0.8",
    destination_ip: str | None = "10.0.0.1",
) -> AlertContext:
    return AlertContext(
        alert_id="alert-1",
        features={"total_fwd_packets": 4.0},
        evidence_id="alert",
        source_ip=source_ip,
        destination_ip=destination_ip,
    )


def _controller(
    predictor, retriever, policy=None, explainer=None
) -> tuple[InvestigationController, MemoryRepo]:
    repo = MemoryRepo()
    config = PolicyConfig()
    controller = InvestigationController(
        matcher=PatternMatcher(predictor),
        retriever=retriever,
        policy=policy or RequeryPolicy(config),
        explainer=explainer or ExplanationGenerator(TemplateExplanationProvider()),
        repository=repo,
        policy_config=config,
    )
    return controller, repo


def _assert_legal(record) -> None:
    previous = None
    for event in record.history:
        assert can_transition(previous, event.state), (previous, event.state)
        previous = event.state


def _run(
    controller: InvestigationController,
    condition: str = "investigation_bounded_requery",
    rounds: int = 2,
    alert: AlertContext | None = None,
):
    record = controller.run(
        ControllerRequest(
            alert=alert or _alert(),
            condition=condition,  # type: ignore[arg-type]
            model_id="m",
            model_name="logistic_baseline",
            model_version="1.test",
            dataset_version="v",
            max_requery_rounds=rounds,
            generate_explanation=True,
            allowed_features=("total_fwd_packets", "flow_duration"),
        )
    )
    _assert_legal(record)
    return record


def test_high_confidence_finalizes_immediately() -> None:
    retriever = Retriever({"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]})
    controller, _repo = _controller(Predictor(_prediction(0.96)), retriever)
    record = _run(controller)
    assert record.verdict == "MALICIOUS"
    assert record.requery_rounds == 0
    assert record.status == "COMPLETED"
    assert record.explanation is not None
    assert record.explanation.summary.startswith("Investigation")


def test_one_round_then_finalize_when_only_source_context_exists() -> None:
    retriever = Retriever(
        {"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]},
    )
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller)
    assert record.requery_rounds == 1
    assert record.verdict == "MALICIOUS"
    assert "same_source_ip" in {item.relationship for item in record.evidence}


def test_two_rounds_retrieve_disjoint_evidence() -> None:
    retriever = Retriever(
        {
            "same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")],
            "same_destination_ip": [_evidence("d", "same_destination_ip", "same_destination_ip")],
        }
    )
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller)
    assert record.requery_rounds == 2
    assert {item.evidence_id for item in record.evidence} >= {"alert", "s", "d"}
    assert record.verdict == "MALICIOUS"


def test_budget_is_capped_at_two_even_if_the_caller_asks_for_more() -> None:
    retriever = Retriever(
        {
            "same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")],
            "same_destination_ip": [_evidence("d", "same_destination_ip", "same_destination_ip")],
        }
    )
    controller, _repo = _controller(
        Predictor(_prediction(0.7)),
        retriever,
        policy=ScriptedPolicy(
            ["same_source_ip", "same_destination_ip", "same_source_ip", "same_destination_ip"]
        ),
    )
    record = _run(controller, rounds=9)
    assert record.requery_rounds == 2
    assert record.verdict == "NEEDS_REVIEW"
    assert record.decision_reason == "requery_budget_exhausted"


def test_duplicate_request_stops_the_investigation() -> None:
    retriever = Retriever({"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]})
    controller, _repo = _controller(
        Predictor(_prediction(0.7)),
        retriever,
        policy=ScriptedPolicy(["same_source_ip"]),
    )
    record = _run(controller)
    assert record.requery_rounds == 1
    assert record.decision_reason == "duplicate_requery_request"


def test_no_new_evidence_needs_review() -> None:
    retriever = Retriever(
        {"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]},
        empty={"same_source_ip"},
    )
    # Availability uses empty set, so candidate_count is 0 and the real policy will not request it.
    # Force the request, then show an empty result.
    retriever.empty = set()
    retriever.actions = {"same_source_ip": []}

    class EmptyButAvailable(Retriever):
        def available_actions(self, alert, exclude_ids):
            return [
                ActionAvailability(
                    action="same_source_ip", candidate_count=3, information_gap="source_context"
                ),
                ActionAvailability(
                    action="same_destination_ip",
                    candidate_count=0,
                    information_gap="destination_context",
                ),
            ]

        def additional(self, alert, request, exclude_ids, retrieval_round):
            return RetrievalResult(records=[], latency_ms=1.0, candidate_count=0, returned_count=0)

    controller, _repo = _controller(Predictor(_prediction(0.7)), EmptyButAvailable({}))
    record = _run(controller)
    assert record.decision_reason == "no_new_evidence"
    assert record.verdict == "NEEDS_REVIEW"


def test_retrieval_failure_preserves_a_review_verdict() -> None:
    retriever = Retriever(
        {"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]},
        fail={"same_source_ip"},
    )
    controller, repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller)
    assert record.verdict == "NEEDS_REVIEW"
    assert record.error_code == "retrieval_failure"
    assert record.predicted_label == "MALICIOUS"
    assert repo.saved[record.investigation_id].verdict == "NEEDS_REVIEW"


def test_model_failure_records_needs_review() -> None:
    controller, repo = _controller(
        Predictor(error=ModelNotReadyError("Train a baseline first.")), Retriever({})
    )
    record = _run(controller)
    assert record.verdict == "NEEDS_REVIEW"
    assert record.error_code == "model_failure"
    assert "verdict" in repo.events


def test_low_confidence_does_not_requery_and_baseline_still_labels() -> None:
    retriever = Retriever({"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]})
    controller, _repo = _controller(Predictor(_prediction(0.2)), retriever)
    record = _run(controller)
    assert record.verdict == "NEEDS_REVIEW"
    assert record.requery_rounds == 0
    assert retriever.additional_calls == 0
    assert record.calibrated_confidence == 0.2
    assert record.raw_scores == {"BENIGN": 0.8, "MALICIOUS": 0.2}
    assessed = next(event for event in record.history if event.state == "ASSESSED")
    assert assessed.detail["confidence_band"] == "low"
    assert assessed.detail["sufficiency"]["source_context"] == "open"
    baseline, _repo = _controller(Predictor(_prediction(0.2)), retriever)
    baseline_record = _run(baseline, condition="ml_baseline")
    assert baseline_record.verdict == "MALICIOUS"
    assert baseline_record.requery_rounds == 0
    assert retriever.initial_calls == 1


def test_invalid_alert_does_not_start_a_record() -> None:
    controller, repo = _controller(Predictor(_prediction(0.9)), Retriever({}))
    with pytest.raises(AlertValidationError):
        controller.run(
            ControllerRequest(
                alert=AlertContext(alert_id="", features={}),
                condition="ml_baseline",
                model_id="m",
                model_name="logistic_baseline",
                model_version="1",
                dataset_version="v",
                max_requery_rounds=2,
                generate_explanation=False,
                allowed_features=(),
            )
        )
    assert repo.events == []


def test_explanation_failure_does_not_drop_the_verdict() -> None:
    class Boom:
        name = "boom"

        def generate(self, packet):
            raise ExplanationError("timed out")

    controller, repo = _controller(
        Predictor(_prediction(0.96)), Retriever({}), explainer=ExplanationGenerator(Boom())
    )
    record = _run(controller, condition="ml_baseline")
    assert record.verdict == "MALICIOUS"
    assert record.explanation is None
    assert record.explanation_error == "timed out"
    assert repo.events.index("verdict") < repo.events.index("explanation_error")
    saved = repo.saved[record.investigation_id]
    assert saved.verdict == "MALICIOUS"
    assert record.verdict == saved.verdict
    assert record.predicted_label == saved.predicted_label
    assert record.calibrated_confidence == saved.calibrated_confidence
    assert record.raw_scores == saved.raw_scores
    assert record.evidence_ids == saved.evidence_ids


def test_no_requery_condition_refers_borderline_cases() -> None:
    retriever = Retriever({"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]})
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller, condition="investigation_no_requery")
    assert record.requery_rounds == 0
    assert record.verdict == "NEEDS_REVIEW"
    assert record.decision_reason == "context_not_retrieved"


def test_no_related_flows_finalizes_borderline_without_requery() -> None:
    retriever = Retriever({})
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller)
    assert record.verdict == "MALICIOUS"
    assert record.decision_reason == "borderline_context_resolved"
    assert record.requery_rounds == 0
    assert retriever.additional_calls == 0
    assert record.raw_scores["MALICIOUS"] == 0.7


def test_missing_ips_do_not_trigger_retrieval() -> None:
    class NoEndpoints(Retriever):
        def initial(self, alert):
            self.initial_calls += 1
            return RetrievalResult(
                records=[
                    _evidence(
                        "alert",
                        "alert_flow",
                        "initial",
                        source_ip=None,
                        destination_ip=None,
                    )
                ],
                latency_ms=1.0,
                candidate_count=1,
                returned_count=1,
            )

    retriever = NoEndpoints(
        {"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]}
    )
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller, alert=_alert(source_ip=None, destination_ip=None))
    assert record.verdict == "NEEDS_REVIEW"
    assert record.decision_reason == "missing_endpoint"
    assert record.requery_rounds == 0
    assert retriever.additional_calls == 0


def test_contradictory_records_are_not_counted() -> None:
    class WrongPeer(Retriever):
        def additional(self, alert, request, exclude_ids, retrieval_round):
            self.additional_calls += 1
            return RetrievalResult(
                records=[
                    _evidence(
                        "foreign",
                        "same_source_ip",
                        "same_source_ip",
                        source_ip="10.9.9.9",
                        destination_ip="10.9.9.9",
                    )
                ],
                latency_ms=1.0,
                candidate_count=1,
                returned_count=1,
            )

    retriever = WrongPeer({"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]})
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller)
    assert record.decision_reason == "contradictory_evidence"
    assert record.verdict == "NEEDS_REVIEW"
    assert "foreign" not in record.evidence_ids
    assert len(record.evidence_ids) == len(set(record.evidence_ids))
    collected = next(
        event
        for event in record.history
        if event.state == "EVIDENCE_COLLECTED" and event.detail.get("action") == "same_source_ip"
    )
    assert collected.detail["contradictory_ids"] == ["foreign"]
    assert collected.detail["retrieval_reason"]


def test_duplicate_evidence_is_counted_once() -> None:
    class Duplicates(Retriever):
        def additional(self, alert, request, exclude_ids, retrieval_round):
            self.additional_calls += 1
            peer = _evidence("s", request.action, request.action)
            return RetrievalResult(
                records=[
                    _evidence("alert", "alert_flow", "initial"),
                    peer,
                    peer.model_copy(update={"source_row": 9}),
                ],
                latency_ms=1.0,
                candidate_count=3,
                returned_count=3,
            )

    retriever = Duplicates(
        {
            "same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")],
            "same_destination_ip": [],
        }
    )
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller)
    assert record.evidence_ids.count("alert") == 1
    assert record.evidence_ids.count("s") == 1
    assert record.verdict == "MALICIOUS"


def test_explanation_cannot_replace_score_or_verdict() -> None:
    class Rewrite:
        name = "rewrite"

        def generate(self, packet):
            from app.schemas.explanation import Explanation

            return Explanation(
                summary="changed",
                interpretation="changed",
                provider="rewrite",
                influential_features=["total_fwd_packets"],
                evidence_references=["alert"],
            )

    controller, repo = _controller(
        Predictor(_prediction(0.96)),
        Retriever({}),
        explainer=ExplanationGenerator(Rewrite()),
    )
    record = _run(controller, condition="ml_baseline")
    saved = repo.saved[record.investigation_id]
    assert saved.verdict == "MALICIOUS"
    assert record.verdict == "MALICIOUS"
    assert record.calibrated_confidence == 0.96
    assert record.raw_scores == saved.raw_scores
    assert record.predicted_label == "MALICIOUS"
    assert record.evidence_ids == saved.evidence_ids
    assert record.evidence == saved.evidence


def test_a_present_endpoint_can_still_be_retrieved_when_the_other_is_missing() -> None:
    class DestMissing(Retriever):
        def initial(self, alert):
            self.initial_calls += 1
            return RetrievalResult(
                records=[_evidence("alert", "alert_flow", "initial", destination_ip=None)],
                latency_ms=1.0,
                candidate_count=1,
                returned_count=1,
            )

    retriever = DestMissing(
        {"same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")]}
    )
    controller, _repo = _controller(Predictor(_prediction(0.7)), retriever)
    record = _run(controller, alert=_alert(destination_ip=None))
    assert record.requery_rounds == 1
    assert "s" in record.evidence_ids
    assert record.decision_reason == "missing_endpoint"
    assert record.verdict == "NEEDS_REVIEW"


def test_invalid_transition_is_refused_and_not_recorded() -> None:
    assert can_transition(None, "CREATED")
    assert not can_transition(None, "PREDICTED")
    assert not can_transition("COMPLETED", "REQUERYING")
    assert not can_transition("VERDICT_RECORDED", "ASSESSED")
    controller, _repo = _controller(Predictor(_prediction(0.96)), Retriever({}))
    history: list = []
    with pytest.raises(InvestigationStateError):
        controller._transition(history, "PREDICTED", {})
    assert history == []
