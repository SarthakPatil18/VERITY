"""State-driven investigation lifecycle.

The controller is the only place that increments the re-query count, and it
never lets that count exceed two. Explanation runs only after the verdict
has been passed to the repository.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime

from app.agents.explanation.generator import ExplanationGenerator
from app.agents.pattern_matching.matcher import PatternMatcher
from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
from app.agents.reasoning.sufficiency import evidence_matches_alert
from app.core.constants import ABSOLUTE_MAX_REQUERY_ROUNDS
from app.core.exceptions import (
    AlertValidationError,
    ExplanationError,
    InvestigationStateError,
    ModelNotReadyError,
    PredictionInputError,
    RetrievalFailed,
)
from app.core.logging import bind_correlation, log_event
from app.core.timeutil import utcnow
from app.schemas.alert import AlertContext
from app.schemas.evidence import EvidenceRecord
from app.schemas.experiment import ExperimentalCondition
from app.schemas.explanation import ExplanationInput
from app.schemas.investigation import HistoryEvent, InvestigationDecision, InvestigationRecord
from app.schemas.prediction import PredictionResult
from app.schemas.requery import RequeryRequest
from app.services.verdict_service import restore_verdict, verdict_snapshot

logger = logging.getLogger(__name__)

PERMITTED_ACTIONS = {"same_source_ip", "same_destination_ip"}

# Legal edges of the investigation state machine. VERDICT_RECORDED is reachable
# from every pre-verdict state so a failure can still be recorded.
_TRANSITIONS: dict[str | None, frozenset[str]] = {
    None: frozenset({"CREATED"}),
    "CREATED": frozenset({"VALIDATED"}),
    "VALIDATED": frozenset({"EVIDENCE_COLLECTED", "PREDICTED", "VERDICT_RECORDED"}),
    "EVIDENCE_COLLECTED": frozenset(
        {"EVIDENCE_COLLECTED", "PREDICTED", "ASSESSED", "VERDICT_RECORDED"}
    ),
    "PREDICTED": frozenset({"ASSESSED", "VERDICT_RECORDED"}),
    "ASSESSED": frozenset({"ASSESSED", "REQUERYING", "VERDICT_RECORDED"}),
    "REQUERYING": frozenset({"EVIDENCE_COLLECTED", "VERDICT_RECORDED"}),
    "VERDICT_RECORDED": frozenset({"EXPLAINED", "COMPLETED"}),
    "EXPLAINED": frozenset({"COMPLETED"}),
    "COMPLETED": frozenset(),
}


def can_transition(previous: str | None, state: str) -> bool:
    return state in _TRANSITIONS.get(previous, frozenset())


@dataclass
class ControllerRequest:
    alert: AlertContext
    condition: ExperimentalCondition
    model_id: str | None
    model_name: str | None
    model_version: str | None
    dataset_version: str | None
    max_requery_rounds: int
    generate_explanation: bool
    allowed_features: tuple[str, ...]
    known_limitations: tuple[str, ...] = ()
    investigation_id: str | None = None


class InvestigationController:
    def __init__(
        self,
        *,
        matcher: PatternMatcher,
        retriever,
        policy: RequeryPolicy,
        explainer: ExplanationGenerator,
        repository,
        policy_config: PolicyConfig,
    ) -> None:
        self._matcher = matcher
        self._retriever = retriever
        self._policy = policy
        self._explainer = explainer
        self._repository = repository
        self._policy_config = policy_config

    def run(self, request: ControllerRequest) -> InvestigationRecord:
        self._validate(request.alert)
        started_at = utcnow()
        started = time.perf_counter()
        investigation_id = request.investigation_id or str(uuid.uuid4())
        history: list[HistoryEvent] = []
        evidence: list[EvidenceRecord] = []
        with bind_correlation(investigation_id=investigation_id):
            self._repository.start(
                investigation_id,
                request.alert.alert_id,
                request.condition,
                started_at,
                request.model_id,
                request.alert.dataset_id,
            )
            try:
                return self._run_opened(
                    request, investigation_id, started_at, started, history, evidence
                )
            except Exception as exc:
                log_event(
                    logger,
                    "investigation_interrupted",
                    level=logging.ERROR,
                    category="application_error",
                    outcome="interrupted",
                    exception_type=type(exc).__name__,
                    alert_id=request.alert.alert_id,
                    condition=request.condition,
                    model_id=request.model_id,
                    duration_ms=_duration_ms(started),
                )
                self._persist_interruption(investigation_id)
                raise

    def _persist_interruption(self, investigation_id: str) -> None:
        self._repository.mark_interrupted(investigation_id)

    def _run_opened(
        self,
        request: ControllerRequest,
        investigation_id: str,
        started_at: datetime,
        started: float,
        history: list[HistoryEvent],
        evidence: list[EvidenceRecord],
    ) -> InvestigationRecord:
        self._transition(history, "CREATED", {})
        self._transition(history, "VALIDATED", {})

        record = InvestigationRecord(
            investigation_id=investigation_id,
            alert_id=request.alert.alert_id,
            status="VALIDATED",
            condition=request.condition,
            model_id=request.model_id,
            model_name=request.model_name,
            model_version=request.model_version,
            dataset_id=request.alert.dataset_id,
            dataset_version=request.dataset_version,
            started_at=started_at,
            history=history,
        )
        retrieval_failures = 0
        retrieval_operations = 0
        rounds = 0
        error_code = None
        error_message = None

        if request.condition != "ml_baseline":
            retrieval_operations += 1
            retrieval_started = time.perf_counter()
            try:
                initial = self._retriever.initial(request.alert)
                source_ip, destination_ip = resolve_endpoints(request.alert, evidence)
                accepted, contradictory_ids, duplicate_ids = admit_records(
                    source_ip, destination_ip, request.alert.evidence_id, initial.records, evidence
                )
                evidence.extend(accepted)
                self._transition(
                    history,
                    "EVIDENCE_COLLECTED",
                    {
                        "latency_ms": initial.latency_ms,
                        "returned": len(accepted),
                        "retrieval_reason": _reason(accepted),
                        "contradictory_ids": contradictory_ids,
                        "duplicate_ids": duplicate_ids,
                    },
                )
                _log_retrieval(
                    phase="initial",
                    outcome="ok",
                    started=retrieval_started,
                    returned=len(accepted),
                    contradictory=len(contradictory_ids),
                    duplicates=len(duplicate_ids),
                    retrieval_latency_ms=initial.latency_ms,
                    alert_id=request.alert.alert_id,
                    condition=request.condition,
                )
            except RetrievalFailed as exc:
                retrieval_failures += 1
                error_code = "retrieval_failure"
                error_message = exc.message
                _log_retrieval(
                    phase="initial",
                    outcome="retrieval_failure",
                    started=retrieval_started,
                    returned=0,
                    alert_id=request.alert.alert_id,
                    condition=request.condition,
                )
                return self._close(
                    request,
                    record,
                    evidence,
                    prediction=None,
                    decision=_review("retrieval_failure"),
                    rounds=0,
                    retrieval_operations=retrieval_operations,
                    retrieval_failures=retrieval_failures,
                    error_code=error_code,
                    error_message=error_message,
                    started=started,
                    history=history,
                )

        if request.condition == "oracle_retrieval":
            retrieval_operations += 1
            retrieval_started = time.perf_counter()
            try:
                neighborhood = self._retriever.neighborhood(
                    request.alert, {item.evidence_id for item in evidence}
                )
                source_ip, destination_ip = resolve_endpoints(request.alert, evidence)
                accepted, contradictory_ids, duplicate_ids = admit_records(
                    source_ip,
                    destination_ip,
                    request.alert.evidence_id,
                    neighborhood.records,
                    evidence,
                )
                evidence.extend(accepted)
                self._transition(
                    history,
                    "EVIDENCE_COLLECTED",
                    {
                        "oracle": True,
                        "latency_ms": neighborhood.latency_ms,
                        "returned": len(accepted),
                        "truncated": neighborhood.truncated,
                        "retrieval_reason": "Oracle neighborhood retrieval without labels.",
                        "contradictory_ids": contradictory_ids,
                        "duplicate_ids": duplicate_ids,
                    },
                )
                _log_retrieval(
                    phase="oracle",
                    outcome="ok",
                    started=retrieval_started,
                    returned=len(accepted),
                    contradictory=len(contradictory_ids),
                    duplicates=len(duplicate_ids),
                    retrieval_latency_ms=neighborhood.latency_ms,
                    alert_id=request.alert.alert_id,
                    condition=request.condition,
                )
            except RetrievalFailed as exc:
                retrieval_failures += 1
                _log_retrieval(
                    phase="oracle",
                    outcome="retrieval_failure",
                    started=retrieval_started,
                    returned=0,
                    alert_id=request.alert.alert_id,
                    condition=request.condition,
                )
                return self._close(
                    request,
                    record,
                    evidence,
                    prediction=None,
                    decision=_review("retrieval_failure"),
                    rounds=0,
                    retrieval_operations=retrieval_operations,
                    retrieval_failures=retrieval_failures,
                    error_code="retrieval_failure",
                    error_message=exc.message,
                    started=started,
                    history=history,
                )

        predict_started = time.perf_counter()
        try:
            prediction = self._matcher.predict(request.alert.features)
        except (ModelNotReadyError, PredictionInputError, AlertValidationError) as exc:
            log_event(
                logger,
                "prediction",
                level=logging.WARNING,
                category="expected",
                outcome="model_failure",
                error_code=exc.code,
                model_id=request.model_id,
                alert_id=request.alert.alert_id,
                condition=request.condition,
                duration_ms=_duration_ms(predict_started),
            )
            return self._close(
                request,
                record,
                evidence,
                prediction=None,
                decision=_review("model_failure"),
                rounds=0,
                retrieval_operations=retrieval_operations,
                retrieval_failures=retrieval_failures,
                error_code="model_failure",
                error_message=exc.message,
                started=started,
                history=history,
            )
        log_event(
            logger,
            "prediction",
            category="expected",
            outcome="ok",
            model_id=request.model_id,
            alert_id=request.alert.alert_id,
            condition=request.condition,
            predicted_label=prediction.predicted_label,
            is_calibrated=prediction.is_calibrated,
            calibrated_confidence=prediction.calibrated_confidence,
            duration_ms=_duration_ms(predict_started),
        )
        self._transition(history, "PREDICTED", {"predicted_label": prediction.predicted_label})

        if request.condition == "ml_baseline":
            decision = _finalize("baseline_classifier")
        else:
            (
                decision,
                rounds,
                retrieval_operations,
                retrieval_failures,
                error_code,
                error_message,
            ) = self._assess(
                request,
                evidence,
                prediction,
                history,
                retrieval_operations,
                retrieval_failures,
            )

        return self._close(
            request,
            record,
            evidence,
            prediction=prediction,
            decision=decision,
            rounds=rounds,
            retrieval_operations=retrieval_operations,
            retrieval_failures=retrieval_failures,
            error_code=error_code,
            error_message=error_message,
            started=started,
            history=history,
        )

    def _assess(
        self,
        request: ControllerRequest,
        evidence: list[EvidenceRecord],
        prediction: PredictionResult,
        history: list[HistoryEvent],
        operations: int,
        failures: int,
    ) -> tuple[InvestigationDecision, int, int, int, str | None, str | None]:
        rounds = 0
        attempted: list[str] = []
        contradictory: set[str] = set()
        error_code: str | None = None
        error_message: str | None = None
        max_rounds = 0
        requery_enabled = False
        if request.condition == "investigation_bounded_requery":
            requery_enabled = True
            max_rounds = min(request.max_requery_rounds, ABSOLUTE_MAX_REQUERY_ROUNDS)
        safety = 0
        decision = _review("unresolved")
        while True:
            safety += 1
            if safety > ABSOLUTE_MAX_REQUERY_ROUNDS + 3:
                decision = _review("requery_budget_exhausted")
                break
            availability = self._retriever.available_actions(
                request.alert, {item.evidence_id for item in evidence}
            )
            source_ip, destination_ip = resolve_endpoints(request.alert, evidence)
            decision = self._policy.decide(
                prediction=prediction,
                evidence=evidence,
                availability=availability,
                attempted=attempted,
                rounds_used=rounds,
                max_rounds=max_rounds,
                requery_enabled=requery_enabled,
                source_ip=source_ip,
                destination_ip=destination_ip,
                contradictory=contradictory,
            )
            self._transition(
                history,
                "ASSESSED",
                {
                    "kind": decision.kind,
                    "reason": decision.reason,
                    "confidence_band": decision.confidence_band,
                    "rounds": rounds,
                    "sufficiency": decision.sufficiency.model_dump(),
                },
            )
            action = decision.action
            if decision.kind != "REQUERY" or action is None:
                break
            if action not in PERMITTED_ACTIONS:
                decision = _review("action_not_permitted")
                break
            if rounds >= max_rounds or rounds >= ABSOLUTE_MAX_REQUERY_ROUNDS:
                decision = _review("requery_budget_exhausted")
                break
            if action in attempted:
                decision = _review("duplicate_requery_request")
                break
            attempted.append(action)
            rounds += 1
            operations += 1
            self._transition(
                history,
                "REQUERYING",
                {
                    "action": action,
                    "round": rounds,
                    "retrieval_reason": decision.reason,
                },
            )
            retrieval_started = time.perf_counter()
            try:
                result = self._retriever.additional(
                    request.alert,
                    RequeryRequest(
                        action=action,  # type: ignore[arg-type]
                        information_gap=decision.information_gap or action,
                        reason=decision.reason,
                        max_records=self._policy_config.max_records,
                    ),
                    {item.evidence_id for item in evidence},
                    rounds,
                )
            except RetrievalFailed as exc:
                failures += 1
                error_code = "retrieval_failure"
                error_message = exc.message
                decision = _review("retrieval_failure")
                _log_requery(
                    outcome="retrieval_failure",
                    started=retrieval_started,
                    round_number=rounds,
                    action=action,
                    condition=request.condition,
                )
                break
            if result.error:
                failures += 1
                error_code = "retrieval_failure"
                error_message = result.error
                decision = _review("retrieval_failure")
                _log_requery(
                    outcome="retrieval_failure",
                    started=retrieval_started,
                    round_number=rounds,
                    action=action,
                    condition=request.condition,
                )
                break
            accepted, contradictory_ids, duplicate_ids = admit_records(
                source_ip, destination_ip, request.alert.evidence_id, result.records, evidence
            )
            if contradictory_ids and not accepted:
                contradictory.add(action)
            evidence.extend(accepted)
            self._transition(
                history,
                "EVIDENCE_COLLECTED",
                {
                    "action": action,
                    "retrieval_reason": decision.reason,
                    "returned": len(accepted),
                    "latency_ms": result.latency_ms,
                    "truncated": result.truncated,
                    "contradictory_ids": contradictory_ids,
                    "duplicate_ids": duplicate_ids,
                },
            )
            _log_requery(
                outcome="ok",
                started=retrieval_started,
                round_number=rounds,
                action=action,
                condition=request.condition,
                returned=len(accepted),
                contradictory=len(contradictory_ids),
                duplicates=len(duplicate_ids),
                retrieval_latency_ms=result.latency_ms,
            )
        return decision, rounds, operations, failures, error_code, error_message

    def _close(
        self,
        request: ControllerRequest,
        record: InvestigationRecord,
        evidence: list[EvidenceRecord],
        *,
        prediction,
        decision: InvestigationDecision,
        rounds: int,
        retrieval_operations: int,
        retrieval_failures: int,
        error_code: str | None,
        error_message: str | None,
        started: float,
        history: list[HistoryEvent],
    ) -> InvestigationRecord:
        if decision.kind == "FINALIZE" and prediction is not None:
            verdict = prediction.predicted_label
        else:
            verdict = "NEEDS_REVIEW"
        investigation_duration_ms = (time.perf_counter() - started) * 1000.0
        record = record.model_copy(
            update={
                "status": "VERDICT_RECORDED",
                "verdict": verdict,
                "predicted_label": None if prediction is None else prediction.predicted_label,
                "raw_scores": None if prediction is None else prediction.raw_scores,
                "calibrated_confidence": None
                if prediction is None
                else prediction.calibrated_confidence,
                "calibrated_probabilities": None
                if prediction is None
                else prediction.calibrated_probabilities,
                "is_calibrated": None if prediction is None else prediction.is_calibrated,
                "model_name": None if prediction is None else prediction.model_name,
                "model_version": request.model_version
                or (None if prediction is None else prediction.model_version),
                "evidence": list(evidence),
                "evidence_ids": [item.evidence_id for item in evidence],
                "retrieval_actions": _actions(evidence),
                "history": list(history),
                "requery_rounds": rounds,
                "retrieval_operations": retrieval_operations,
                "retrieval_failures": retrieval_failures,
                "decision_reason": decision.reason,
                "investigation_duration_ms": investigation_duration_ms,
                "error_code": error_code,
                "error_message": error_message,
            }
        )
        self._transition(
            history, "VERDICT_RECORDED", {"verdict": verdict, "reason": decision.reason}
        )
        record = record.model_copy(update={"history": list(history)})
        persist_started = time.perf_counter()
        self._repository.save_verdict(record)
        log_event(
            logger,
            "verdict_persisted",
            category="expected",
            outcome="ok",
            alert_id=record.alert_id,
            condition=request.condition,
            model_id=request.model_id,
            verdict=verdict,
            reason=decision.reason,
            error_code=error_code,
            requery_rounds=rounds,
            duration_ms=_duration_ms(persist_started),
        )
        if verdict == "NEEDS_REVIEW":
            log_event(
                logger,
                "needs_review",
                category="expected",
                outcome="needs_review",
                alert_id=record.alert_id,
                condition=request.condition,
                model_id=request.model_id,
                reason=decision.reason,
                error_code=error_code,
                requery_rounds=rounds,
            )
        snapshot = verdict_snapshot(record)
        evidence_ids = list(record.evidence_ids)
        evidence = list(record.evidence)

        if request.generate_explanation:
            record = self._explain(request, record, prediction, decision.reason)
            record = restore_verdict(record, snapshot)
            if record.evidence_ids != evidence_ids or record.evidence != evidence:
                record = record.model_copy(
                    update={"evidence_ids": evidence_ids, "evidence": evidence}
                )

        ended = utcnow()
        duration_ms = (time.perf_counter() - started) * 1000.0
        completed_history = list(record.history)
        self._transition(completed_history, "COMPLETED", {})
        record = record.model_copy(
            update={
                "status": "COMPLETED",
                "ended_at": ended,
                "duration_ms": duration_ms,
                "history": completed_history,
            }
        )
        self._repository.mark_completed(
            record.investigation_id,
            ended,
            duration_ms,
            [event.model_dump(mode="json") for event in record.history],
        )
        log_event(
            logger,
            "investigation_completed",
            category="expected",
            outcome="completed",
            alert_id=record.alert_id,
            condition=request.condition,
            model_id=request.model_id,
            verdict=record.verdict,
            reason=record.decision_reason,
            error_code=record.error_code,
            requery_rounds=record.requery_rounds,
            retrieval_operations=record.retrieval_operations,
            retrieval_failures=record.retrieval_failures,
            explanation_error=record.explanation_error is not None,
            duration_ms=duration_ms,
        )
        return record

    def _explain(self, request, record, prediction, reason: str) -> InvestigationRecord:
        contributions = None if prediction is None else prediction.feature_contributions
        raw_scores = None if prediction is None else prediction.raw_scores
        packet = ExplanationInput(
            investigation_id=record.investigation_id,
            verdict=str(record.verdict),
            predicted_label=record.predicted_label,
            raw_scores=raw_scores,
            calibrated_confidence=record.calibrated_confidence,
            is_calibrated=record.is_calibrated,
            decision_reason=reason,
            model_name=record.model_name,
            model_version=record.model_version,
            feature_contributions=contributions,
            allowed_features=request.allowed_features,
            evidence=tuple(item.model_dump(mode="json") for item in record.evidence),
            known_limitations=request.known_limitations,
            condition=request.condition,
        )
        explain_started = time.perf_counter()
        try:
            explanation = self._explainer.generate(packet)
        except ExplanationError as exc:
            self._repository.save_explanation_error(record.investigation_id, exc.message)
            log_event(
                logger,
                "explanation_failed",
                level=logging.WARNING,
                category="expected",
                outcome=exc.code,
                alert_id=record.alert_id,
                condition=request.condition,
                model_id=request.model_id,
                duration_ms=_duration_ms(explain_started),
            )
            return record.model_copy(update={"explanation_error": exc.message})
        except Exception as exc:
            message = "Explanation generation failed."
            self._repository.save_explanation_error(record.investigation_id, message)
            log_event(
                logger,
                "explanation_failed",
                level=logging.ERROR,
                category="application_error",
                outcome="error",
                exception_type=type(exc).__name__,
                alert_id=record.alert_id,
                condition=request.condition,
                model_id=request.model_id,
                duration_ms=_duration_ms(explain_started),
            )
            return record.model_copy(update={"explanation_error": message})
        self._repository.save_explanation(
            record.investigation_id,
            explanation.model_dump(mode="json"),
            explanation.provider,
        )
        explain_duration_ms = _duration_ms(explain_started)
        log_event(
            logger,
            "explanation_generated",
            category="expected",
            outcome="ok",
            alert_id=record.alert_id,
            condition=request.condition,
            model_id=request.model_id,
            provider=explanation.provider,
            cited_features=len(explanation.influential_features),
            evidence_references=len(explanation.evidence_references),
            duration_ms=explain_duration_ms,
        )
        self._transition(
            record.history,
            "EXPLAINED",
            {"provider": explanation.provider, "explanation_latency_ms": explain_duration_ms},
        )
        return record.model_copy(
            update={
                "explanation": explanation,
                "explanation_provider": explanation.provider,
                "history": list(record.history),
            }
        )

    def _validate(self, alert: AlertContext) -> None:
        if not alert.alert_id:
            raise AlertValidationError("An alert id is required.")
        if not alert.features:
            raise AlertValidationError("An alert needs a feature map.")
        from app.core.security import reject_forbidden_feature_keys

        reject_forbidden_feature_keys(dict(alert.features))

    def _transition(self, history: list[HistoryEvent], state: str, detail: dict) -> None:
        previous = history[-1].state if history else None
        if not can_transition(previous, state):
            raise InvestigationStateError(
                f"Investigation cannot move from {previous or 'start'} to {state}."
            )
        history.append(HistoryEvent(state=state, at=utcnow(), detail=detail))


def resolve_endpoints(
    alert: AlertContext, evidence: list[EvidenceRecord]
) -> tuple[str | None, str | None]:
    """Endpoint used for sufficiency: the alert, then the retrieved alert flow."""
    source = alert.source_ip
    destination = alert.destination_ip
    for item in evidence:
        if item.evidence_id != alert.evidence_id and item.relationship != "alert_flow":
            continue
        if source is None:
            source = item.source_ip
        if destination is None:
            destination = item.destination_ip
    return source, destination


def admit_records(
    source_ip: str | None,
    destination_ip: str | None,
    alert_evidence_id: str | None,
    records: list[EvidenceRecord],
    existing: list[EvidenceRecord],
) -> tuple[list[EvidenceRecord], list[str], list[str]]:
    """Keep records that are new and that satisfy the relationship they claim.

    Returns accepted records, contradictory ids, and duplicate ids. Contradictory
    and duplicate ids are not added to the investigation evidence.
    """
    seen = {item.evidence_id for item in existing}
    accepted: list[EvidenceRecord] = []
    contradictory: list[str] = []
    duplicates: list[str] = []
    for record in records:
        if record.evidence_id in seen:
            duplicates.append(record.evidence_id)
            continue
        if not evidence_matches_alert(source_ip, destination_ip, alert_evidence_id, record):
            contradictory.append(record.evidence_id)
            continue
        seen.add(record.evidence_id)
        accepted.append(record)
    return accepted, contradictory, duplicates


def _duration_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


def _log_retrieval(
    *,
    phase: str,
    outcome: str,
    started: float,
    returned: int,
    alert_id: str,
    condition: str,
    contradictory: int | None = None,
    duplicates: int | None = None,
    retrieval_latency_ms: float | None = None,
) -> None:
    log_event(
        logger,
        "evidence_retrieval",
        category="expected",
        outcome=outcome,
        phase=phase,
        alert_id=alert_id,
        condition=condition,
        returned=returned,
        contradictory=contradictory,
        duplicates=duplicates,
        retrieval_latency_ms=retrieval_latency_ms,
        duration_ms=_duration_ms(started),
    )


def _log_requery(
    *,
    outcome: str,
    started: float,
    round_number: int,
    action: str,
    condition: str,
    returned: int | None = None,
    contradictory: int | None = None,
    duplicates: int | None = None,
    retrieval_latency_ms: float | None = None,
) -> None:
    log_event(
        logger,
        "requery",
        category="expected",
        outcome=outcome,
        round=round_number,
        action=action,
        condition=condition,
        returned=returned,
        contradictory=contradictory,
        duplicates=duplicates,
        retrieval_latency_ms=retrieval_latency_ms,
        duration_ms=_duration_ms(started),
    )


def _reason(records: list[EvidenceRecord]) -> str | None:
    if not records:
        return None
    return records[0].retrieval_reason


def _actions(evidence: list[EvidenceRecord]) -> list[str]:
    actions: list[str] = []
    for item in evidence:
        if item.retrieval_action not in actions:
            actions.append(item.retrieval_action)
    return actions


def _review(reason: str) -> InvestigationDecision:
    from app.schemas.investigation import EvidenceSufficiency

    return InvestigationDecision(
        kind="NEEDS_REVIEW",
        reason=reason,
        sufficiency=EvidenceSufficiency(
            has_alert_flow=False,
            source_context="unavailable",
            destination_context="unavailable",
            evidence_count=0,
            gaps=[],
        ),
    )


def _finalize(reason: str) -> InvestigationDecision:
    from app.schemas.investigation import EvidenceSufficiency

    return InvestigationDecision(
        kind="FINALIZE",
        reason=reason,
        sufficiency=EvidenceSufficiency(
            has_alert_flow=False,
            source_context="unavailable",
            destination_context="unavailable",
            evidence_count=0,
            gaps=[],
        ),
    )
