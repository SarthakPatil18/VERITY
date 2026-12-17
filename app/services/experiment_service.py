"""Run one experimental condition and store metrics computed from that run."""

from __future__ import annotations

import logging
import platform
import time
from pathlib import Path
from uuid import uuid4

import numpy
import sklearn
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, ExperimentError, NotFoundError, VerityError
from app.core.logging import bind_correlation, log_event
from app.core.timeutil import utcnow
from app.evaluation.cohort import cohort_digest, run_fingerprint, select_cohort
from app.evaluation.comparison import compare_experiments
from app.evaluation.faithfulness import evaluate_fidelity
from app.evaluation.metrics import experiment_metrics
from app.schemas.experiment import ExperimentCreateRequest, ExperimentResponse
from app.services.alert_service import AlertService
from app.services.dataset_cache import DatasetCache
from app.services.investigation_service import InvestigationService
from app.services.model_service import ModelService
from app.storage.repositories import DatasetRepository, ExperimentRepository, GroundTruthRepository
from app.storage.tables import ExperimentTable

logger = logging.getLogger(__name__)

CONDITION_CLAIM = {
    "ml_baseline": "Classifier label on the alert flow. No retrieval.",
    "investigation_no_requery": "Stopping policy with re-query disabled. The score is unchanged.",
    "investigation_bounded_requery": (
        "At most two re-query rounds. Retrieved flows do not change the score."
    ),
    "oracle_retrieval": (
        "Upper bound on retrieved flow context. Not an accuracy upper bound. Labels are not read."
    ),
}


class ExperimentService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        cache: DatasetCache,
        investigations: InvestigationService,
    ) -> None:
        self._session = session
        self._settings = settings
        self._cache = cache
        self._investigations = investigations
        self._alerts = AlertService(session, settings, cache)
        self._models = ModelService(session, settings, cache)
        self._datasets = DatasetRepository(session)
        self._truth = GroundTruthRepository(session)
        self._experiments = ExperimentRepository(session)

    def run(self, request: ExperimentCreateRequest) -> ExperimentResponse:
        dataset = self._datasets.get(request.dataset_id)
        if dataset is None:
            raise NotFoundError(f"Dataset {request.dataset_id} was not found.")
        model_row, predictor = self._models.load_predictor(request.model_id)
        if model_row.dataset_id != dataset.id:
            raise VerityError(
                "The model was trained on a different dataset than the one requested."
            )
        frame, metadata = self._cache.load(
            dataset.id,
            Path(dataset.artifact_path),
            dataset.content_hash,
            self._settings.artifact_dir,
        )
        subset = frame.loc[frame["split"] == request.split]
        evidence_ids = select_cohort(
            [str(value) for value in subset["evidence_id"].tolist()],
            seed=request.seed,
            limit=request.limit,
        )
        if not evidence_ids:
            raise ExperimentError(f"Split '{request.split}' has no evidence ids.")
        split_info = dict(metadata.get("split") or {})
        model_metadata = dict(model_row.metadata_json or {})
        digest = cohort_digest(evidence_ids)
        fingerprint_parts = {
            "dataset_id": dataset.id,
            "dataset_version": dataset.version,
            "content_hash": dataset.content_hash,
            "model_id": model_row.id,
            "model_version": model_row.version,
            "condition": request.condition,
            "seed": request.seed,
            "split": request.split,
            "limit": request.limit,
            "faithfulness_sample_size": request.faithfulness_sample_size,
            "generate_explanation": request.generate_explanation,
            "finalize_confidence": self._settings.finalize_confidence,
            "review_confidence": self._settings.review_confidence,
            "max_requery_rounds": self._settings.max_requery_rounds,
            "llm_provider": self._settings.llm_provider,
            "cohort_sha256": digest,
            "calibration_method": model_row.calibration_method,
            "artifact_sha256": model_row.artifact_sha256,
            "retrieval": {
                "max_evidence_per_action": self._settings.max_evidence_per_action,
                "oracle_max_evidence": self._settings.oracle_max_evidence,
                "temporal_window_seconds": self._settings.temporal_window_seconds,
            },
            "runtime": {
                "python": platform.python_version(),
                "numpy": numpy.__version__,
                "scikit_learn": sklearn.__version__,
            },
        }
        fingerprint = run_fingerprint(fingerprint_parts)
        if not request.allow_repeat:
            existing = self._experiments.find_by_fingerprint(fingerprint)
            if existing is not None:
                log_event(
                    logger,
                    "experiment_execution",
                    level=logging.WARNING,
                    category="expected",
                    outcome="conflict",
                    dataset_id=dataset.id,
                    model_id=model_row.id,
                    condition=request.condition,
                    existing_experiment_id=existing.id,
                )
                raise ConflictError(
                    f"Experiment {existing.id} already stores this configuration. "
                    "It was left unchanged. Set allow_repeat to store a new run beside it."
                )
        limitations = [
            "The classifier scores the alert flow only. Retrieved flows do not change that score.",
            "Re-query can change FINALIZE versus NEEDS_REVIEW for borderline confidence. It is not treated as proof that neighbors confirm the label.",
            "The oracle condition retrieves the available flow neighborhood without reading labels. It is an upper bound on context, not an accuracy upper bound.",
            "Ground truth is joined after the controller returns and is not a model, retrieval, or oracle input.",
            "The four conditions share a cohort built from sorted evidence ids, the experiment seed, and the limit.",
            *list(metadata.get("limitations", [])),
        ]
        if request.limit is not None:
            limitations.append(
                f"This run used {len(evidence_ids)} alerts from split '{request.split}', not the full split."
            )
        if self._settings.llm_provider == "template":
            limitations.append(
                "Explanations were produced by the deterministic template provider, not a language model. "
                "A fidelity gap on that explanation checks the perturbation code."
            )
        config = {
            **fingerprint_parts,
            "run_fingerprint": fingerprint,
            "condition_claim": CONDITION_CLAIM[request.condition],
            "dataset_id": dataset.id,
            "dataset_version": dataset.version,
            "content_hash": dataset.content_hash,
            "model_id": model_row.id,
            "model_version": model_row.version,
            "model_seed": model_metadata.get("seed"),
            "model_algorithm": model_row.algorithm,
            "calibration_method": model_row.calibration_method,
            "artifact_sha256": model_row.artifact_sha256,
            "split_details": {
                "name": request.split,
                "strategy": split_info.get("split_strategy"),
                "algorithm_version": split_info.get("split_algorithm_version"),
                "seed": split_info.get("seed"),
                "counts": split_info.get("split_counts"),
                "train_fraction": split_info.get("train_fraction"),
                "validation_fraction": split_info.get("validation_fraction"),
                "test_fraction": split_info.get("test_fraction"),
            },
            "seeds": {
                "experiment": request.seed,
                "split": split_info.get("seed"),
                "model": model_metadata.get("seed"),
            },
            "cohort_evidence_ids": evidence_ids,
            "cohort_size": len(evidence_ids),
        }
        experiment_id = str(uuid4())
        row = ExperimentTable(
            id=experiment_id,
            name=request.name,
            status="RUNNING",
            condition=request.condition,
            dataset_id=dataset.id,
            model_id=model_row.id,
            dataset_version=dataset.version,
            model_version=model_row.version,
            seed=request.seed,
            run_fingerprint=None if request.allow_repeat else fingerprint,
            config_json=config,
            limitations_json=limitations,
            investigation_ids_json=[],
            started_at=utcnow(),
        )
        self._experiments.add(row)
        started_run = time.perf_counter()
        outcomes: list[dict] = []
        cases: list[dict] = []
        investigation_ids: list[str] = []
        failures = 0
        fidelity_used = 0
        try:
            for evidence_id in evidence_ids:
                try:
                    with bind_correlation(experiment_id=experiment_id):
                        alert = self._alerts.create_from_dataset(dataset.id, evidence_id)
                        record = self._investigations.run(
                            alert_id=alert.alert_id,
                            model_id=model_row.id,
                            condition=request.condition,
                            generate_explanation=request.generate_explanation,
                        )
                except VerityError as exc:
                    failures += 1
                    cases.append(
                        {
                            "evidence_id": evidence_id,
                            "included": False,
                            "exclusion_reason": exc.message,
                            "ground_truth_joined_after_investigation": False,
                        }
                    )
                    continue
                truth = self._truth.get(alert.alert_id)
                if truth is None:
                    failures += 1
                    cases.append(
                        {
                            "evidence_id": evidence_id,
                            "investigation_id": record.investigation_id,
                            "included": False,
                            "exclusion_reason": "Ground truth was missing after the investigation.",
                            "predicted_label": record.predicted_label,
                            "calibrated_confidence": record.calibrated_confidence,
                            "verdict": record.verdict,
                            "decision_reason": record.decision_reason,
                            "ground_truth_joined_after_investigation": False,
                        }
                    )
                    continue
                fidelity = None
                if (
                    record.explanation
                    and record.explanation.influential_features
                    and fidelity_used < request.faithfulness_sample_size
                ):
                    fidelity = evaluate_fidelity(
                        predictor, alert.features, record.explanation.influential_features
                    )
                    fidelity_used += 1
                tokens = None
                if record.explanation and record.explanation.prompt_tokens is not None:
                    tokens = (record.explanation.prompt_tokens or 0) + (
                        record.explanation.completion_tokens or 0
                    )
                provenance = _provenance(record)
                retrieval_latency_ms = _retrieval_latency_ms(record.history)
                explanation_latency_ms = _explanation_latency_ms(record.history)
                outcome = {
                    "evidence_id": evidence_id,
                    "verdict": record.verdict,
                    "predicted_label": record.predicted_label,
                    "truth": truth.label_binary,
                    "probability_malicious": _probability(record.calibrated_probabilities),
                    "raw_probability_malicious": _probability(record.raw_scores),
                    "duration_ms": record.duration_ms or 0.0,
                    "requery_rounds": record.requery_rounds,
                    "evidence_count": len(record.evidence_ids),
                    "retrieval_operations": record.retrieval_operations,
                    "retrieval_failures": record.retrieval_failures,
                    "retrieval_latency_ms": retrieval_latency_ms,
                    "explanation_latency_ms": explanation_latency_ms,
                    "llm_provider": record.explanation_provider,
                    "explanation_error": record.explanation_error,
                    "llm_tokens": tokens,
                    "fidelity_gap": None if fidelity is None else fidelity.get("fidelity_gap"),
                    "fidelity": fidelity,
                }
                outcomes.append(outcome)
                investigation_ids.append(record.investigation_id)
                cases.append(
                    {
                        "evidence_id": evidence_id,
                        "investigation_id": record.investigation_id,
                        "included": True,
                        "exclusion_reason": None,
                        "predicted_label": record.predicted_label,
                        "calibrated_confidence": record.calibrated_confidence,
                        "calibrated_probability_malicious": outcome["probability_malicious"],
                        "raw_probability_malicious": outcome["raw_probability_malicious"],
                        "is_calibrated": record.is_calibrated,
                        "verdict": record.verdict,
                        "decision_reason": record.decision_reason,
                        "requery_rounds": record.requery_rounds,
                        "requery_reasons": _requery_reasons(record.history),
                        "retrieval_reasons": [item["retrieval_reason"] for item in provenance],
                        "evidence_ids": list(record.evidence_ids),
                        "evidence_provenance": provenance,
                        "retrieval_operations": record.retrieval_operations,
                        "retrieval_failures": record.retrieval_failures,
                        "retrieval_latency_ms": retrieval_latency_ms,
                        "explanation_latency_ms": explanation_latency_ms,
                        "duration_ms": record.duration_ms,
                        "explanation_provider": record.explanation_provider,
                        "explanation_error": record.explanation_error,
                        "fidelity": _public_fidelity(fidelity),
                        "ground_truth_label": truth.label_binary,
                        "ground_truth_joined_after_investigation": True,
                    }
                )
        except Exception as exc:
            row.status = "FAILED"
            row.run_fingerprint = None
            row.error_message = "The experiment stopped on an unexpected error."
            row.investigation_ids_json = investigation_ids
            row.metrics_json = {"cases": cases, "n_excluded": failures}
            row.ended_at = utcnow()
            self._experiments.save(row)
            _log_experiment(
                started_run,
                experiment_id=experiment_id,
                request=request,
                dataset_id=dataset.id,
                model_id=model_row.id,
                status="FAILED",
                n_included=len(investigation_ids),
                n_excluded=failures,
                n_cohort=len(evidence_ids),
                exception_type=type(exc).__name__,
            )
            raise ExperimentError(row.error_message) from exc
        if not outcomes:
            row.status = "FAILED"
            row.run_fingerprint = None
            row.error_message = (
                "Every alert in the experiment failed before a verdict was recorded."
            )
            row.limitations_json = [*limitations, f"{failures} alerts failed."]
            row.metrics_json = {
                "cases": cases,
                "n_excluded": failures,
                "n_cohort": len(evidence_ids),
            }
            row.ended_at = utcnow()
            self._experiments.save(row)
            _log_experiment(
                started_run,
                experiment_id=experiment_id,
                request=request,
                dataset_id=dataset.id,
                model_id=model_row.id,
                status="FAILED",
                n_included=0,
                n_excluded=failures,
                n_cohort=len(evidence_ids),
                exception_type="ExperimentError",
            )
            raise ExperimentError(row.error_message)
        if failures:
            limitations.append(f"{failures} alerts failed and were excluded from the metrics.")
        metrics = experiment_metrics(
            outcomes,
            calibration_method=model_row.calibration_method,
            n_cohort=len(evidence_ids),
            n_excluded=failures,
        )
        metrics["cases"] = cases
        row.status = "COMPLETED"
        row.metrics_json = metrics
        row.limitations_json = limitations
        row.investigation_ids_json = investigation_ids
        row.error_message = None
        row.ended_at = utcnow()
        self._experiments.save(row)
        _log_experiment(
            started_run,
            experiment_id=experiment_id,
            request=request,
            dataset_id=dataset.id,
            model_id=model_row.id,
            status="COMPLETED",
            n_included=len(investigation_ids),
            n_excluded=failures,
            n_cohort=len(evidence_ids),
        )
        return _to_response(row)

    def get(self, experiment_id: str) -> ExperimentResponse:
        row = self._experiments.get(experiment_id)
        if row is None:
            raise NotFoundError(f"Experiment {experiment_id} was not found.")
        return _to_response(row)

    def list(self, limit: int, offset: int) -> tuple[list[ExperimentResponse], int]:
        rows, total = self._experiments.list(limit, offset)
        return [_to_response(row, include_cases=False) for row in rows], total

    def latest(self) -> ExperimentResponse | None:
        rows, _total = self._experiments.list(limit=1, offset=0)
        if not rows:
            return None
        return _to_response(rows[0])

    def compare(
        self,
        baseline_experiment_id: str,
        candidate_experiment_id: str,
        *,
        n_bootstrap: int = 1000,
        seed: int = 42,
    ) -> dict:
        """Run paired statistical comparison between two stored experiment runs."""
        exp_a = self.get(baseline_experiment_id).model_dump()
        exp_b = self.get(candidate_experiment_id).model_dump()
        try:
            result = compare_experiments(
                exp_a,
                exp_b,
                n_bootstrap=n_bootstrap,
                seed=seed,
            )
        except ValueError as exc:
            raise ExperimentError(str(exc)) from exc
        return {
            "baseline_experiment_id": baseline_experiment_id,
            "candidate_experiment_id": candidate_experiment_id,
            **result,
        }


def _log_experiment(
    started: float,
    *,
    experiment_id: str,
    request: ExperimentCreateRequest,
    dataset_id: str,
    model_id: str,
    status: str,
    n_included: int,
    n_excluded: int,
    n_cohort: int,
    exception_type: str | None = None,
) -> None:
    failed = status != "COMPLETED"
    log_event(
        logger,
        "experiment_execution",
        level=logging.ERROR if failed else logging.INFO,
        category="application_error" if failed else "expected",
        outcome=status.lower(),
        experiment_id=experiment_id,
        dataset_id=dataset_id,
        model_id=model_id,
        condition=request.condition,
        split=request.split,
        seed=request.seed,
        n_included=n_included,
        n_excluded=n_excluded,
        n_cohort=n_cohort,
        exception_type=exception_type,
        duration_ms=(time.perf_counter() - started) * 1000.0,
    )


def _provenance(record) -> list[dict]:
    """File, row, and relationship for each accepted record.

    Addresses and feature values stay on the investigation row. The case
    line is the exportable index of where the evidence came from.
    """
    rows = []
    for item in record.evidence:
        rows.append(
            {
                "evidence_id": item.evidence_id,
                "source_file": item.source_file,
                "source_row": item.source_row,
                "relationship": item.relationship,
                "retrieval_action": item.retrieval_action,
                "retrieval_round": item.retrieval_round,
                "retrieval_reason": item.retrieval_reason,
            }
        )
    return rows


def _retrieval_latency_ms(history: list) -> float:
    total = 0.0
    for event in history:
        value = event.detail.get("latency_ms")
        if isinstance(value, int | float):
            total += float(value)
    return total


def _explanation_latency_ms(history: list) -> float:
    total = 0.0
    for event in history:
        value = event.detail.get("explanation_latency_ms")
        if isinstance(value, int | float):
            total += float(value)
    return total


def _requery_reasons(history: list) -> list[str]:
    reasons: list[str] = []
    for event in history:
        if event.state != "REQUERYING":
            continue
        reason = event.detail.get("retrieval_reason")
        if isinstance(reason, str) and reason:
            reasons.append(reason)
    return reasons


def _public_fidelity(fidelity: dict | None) -> dict | None:
    if fidelity is None:
        return None
    return {
        "defined": fidelity.get("defined"),
        "fidelity_gap": fidelity.get("fidelity_gap"),
        "influential_feature_impact": fidelity.get("influential_feature_impact"),
        "control_feature_impact": fidelity.get("control_feature_impact"),
        "cited_features": fidelity.get("cited_features"),
        "control_features": fidelity.get("control_features"),
        "deltas": fidelity.get("deltas"),
        "undefined_reason": fidelity.get("undefined_reason"),
        "formula": fidelity.get("formula"),
    }


def _probability(scores: dict | None) -> float | None:
    if not scores or "MALICIOUS" not in scores:
        return None
    return float(scores["MALICIOUS"])


def _to_response(row: ExperimentTable, *, include_cases: bool = True) -> ExperimentResponse:
    return ExperimentResponse(
        experiment_id=row.id,
        name=row.name,
        status=row.status,
        condition=row.condition,
        dataset_id=row.dataset_id,
        dataset_version=row.dataset_version,
        model_id=row.model_id,
        model_version=row.model_version,
        seed=row.seed,
        config=row.config_json or {},
        metrics=_public_metrics(row.metrics_json, include_cases=include_cases),
        limitations=list(row.limitations_json or []),
        investigation_ids=list(row.investigation_ids_json or []),
        error=row.error_message,
        started_at=row.started_at,
        ended_at=row.ended_at,
    )


def _public_metrics(metrics: dict | None, *, include_cases: bool) -> dict | None:
    """Drop the per-case log from list responses.

    The case log is the large part of a run, and it is also where evaluation
    joins ground-truth labels after the investigation. Fetch one experiment
    to read it.
    """
    if metrics is None or include_cases:
        return metrics
    published = {key: value for key, value in metrics.items() if key != "cases"}
    cases = metrics.get("cases")
    if isinstance(cases, list):
        published["case_count"] = len(cases)
        published["cases_omitted"] = True
    return published
