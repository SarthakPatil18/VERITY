"""Run one experimental condition and store metrics computed from that run."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ExperimentError, NotFoundError, VerityError
from app.core.timeutil import utcnow
from app.evaluation.faithfulness import evaluate_fidelity
from app.evaluation.metrics import experiment_metrics
from app.schemas.experiment import ExperimentCreateRequest, ExperimentResponse
from app.services.alert_service import AlertService
from app.services.dataset_cache import DatasetCache
from app.services.investigation_service import InvestigationService
from app.services.model_service import ModelService
from app.storage.repositories import DatasetRepository, ExperimentRepository, GroundTruthRepository
from app.storage.tables import ExperimentTable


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
        evidence_ids = [str(value) for value in subset["evidence_id"].tolist()]
        rng = np.random.default_rng(request.seed)
        rng.shuffle(evidence_ids)
        if request.limit is not None:
            evidence_ids = evidence_ids[: request.limit]
        limitations = [
            "The classifier scores the alert flow only. Retrieved flows do not change that score.",
            "Re-query can change FINALIZE versus NEEDS_REVIEW for borderline confidence. It is not treated as proof that neighbors confirm the label.",
            "The oracle condition retrieves the available flow neighborhood without reading labels. It is an evidence-completeness bound, not an accuracy oracle.",
            *list(metadata.get("limitations", [])),
        ]
        if request.limit is not None:
            limitations.append(
                f"This run used {len(evidence_ids)} alerts from split '{request.split}', not the full split."
            )
        if self._settings.llm_provider == "template":
            limitations.append(
                "Explanations were produced by the deterministic template provider, not a language model."
            )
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
            config_json={
                "split": request.split,
                "limit": request.limit,
                "generate_explanation": request.generate_explanation,
                "faithfulness_sample_size": request.faithfulness_sample_size,
                "finalize_confidence": self._settings.finalize_confidence,
                "review_confidence": self._settings.review_confidence,
                "max_requery_rounds": self._settings.max_requery_rounds,
                "llm_provider": self._settings.llm_provider,
                "seed": request.seed,
            },
            limitations_json=limitations,
            investigation_ids_json=[],
            started_at=utcnow(),
        )
        self._experiments.add(row)
        outcomes: list[dict] = []
        investigation_ids: list[str] = []
        failures = 0
        fidelity_used = 0
        try:
            for evidence_id in evidence_ids:
                try:
                    alert = self._alerts.create_from_dataset(dataset.id, evidence_id)
                    record = self._investigations.run(
                        alert_id=alert.alert_id,
                        model_id=model_row.id,
                        condition=request.condition,
                        generate_explanation=request.generate_explanation,
                    )
                except VerityError:
                    failures += 1
                    continue
                truth = self._truth.get(alert.alert_id)
                if truth is None:
                    failures += 1
                    continue
                gap = None
                if (
                    record.explanation
                    and record.explanation.influential_features
                    and fidelity_used < request.faithfulness_sample_size
                ):
                    fidelity = evaluate_fidelity(
                        predictor, alert.features, record.explanation.influential_features
                    )
                    gap = fidelity.get("fidelity_gap")
                    fidelity_used += 1
                tokens = None
                if record.explanation and record.explanation.prompt_tokens is not None:
                    tokens = (record.explanation.prompt_tokens or 0) + (
                        record.explanation.completion_tokens or 0
                    )
                outcomes.append(
                    {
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
                        "llm_provider": record.explanation_provider,
                        "explanation_error": record.explanation_error,
                        "llm_tokens": tokens,
                        "fidelity_gap": gap,
                    }
                )
                investigation_ids.append(record.investigation_id)
        except Exception as exc:
            row.status = "FAILED"
            row.error_message = "The experiment stopped on an unexpected error."
            row.investigation_ids_json = investigation_ids
            row.ended_at = utcnow()
            self._experiments.save(row)
            raise ExperimentError(row.error_message) from exc
        if not outcomes:
            row.status = "FAILED"
            row.error_message = (
                "Every alert in the experiment failed before a verdict was recorded."
            )
            row.limitations_json = [*limitations, f"{failures} alerts failed."]
            row.ended_at = utcnow()
            self._experiments.save(row)
            raise ExperimentError(row.error_message)
        if failures:
            limitations.append(f"{failures} alerts failed and were excluded from the metrics.")
        metrics = experiment_metrics(outcomes, calibration_method=model_row.calibration_method)
        row.status = "COMPLETED"
        row.metrics_json = metrics
        row.limitations_json = limitations
        row.investigation_ids_json = investigation_ids
        row.error_message = None
        row.ended_at = utcnow()
        self._experiments.save(row)
        return _to_response(row)

    def get(self, experiment_id: str) -> ExperimentResponse:
        row = self._experiments.get(experiment_id)
        if row is None:
            raise NotFoundError(f"Experiment {experiment_id} was not found.")
        return _to_response(row)

    def list(self, limit: int, offset: int) -> tuple[list[ExperimentResponse], int]:
        rows, total = self._experiments.list(limit, offset)
        return [_to_response(row) for row in rows], total

    def latest(self) -> ExperimentResponse | None:
        rows, _total = self._experiments.list(limit=1, offset=0)
        if not rows:
            return None
        return _to_response(rows[0])


def _probability(scores: dict | None) -> float | None:
    if not scores or "MALICIOUS" not in scores:
        return None
    return float(scores["MALICIOUS"])


def _to_response(row: ExperimentTable) -> ExperimentResponse:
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
        metrics=row.metrics_json,
        limitations=list(row.limitations_json or []),
        investigation_ids=list(row.investigation_ids_json or []),
        error=row.error_message,
        started_at=row.started_at,
        ended_at=row.ended_at,
    )
