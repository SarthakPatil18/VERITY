"""Wire the controller to a stored alert, model, and evidence pool."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from app.agents.explanation.generator import ExplanationGenerator
from app.agents.pattern_matching.matcher import PatternMatcher
from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
from app.agents.retrieval.retriever import DatasetEvidenceRetriever
from app.core.config import Settings
from app.schemas.experiment import ExperimentalCondition
from app.schemas.investigation import InvestigationRecord
from app.services.alert_service import AlertService
from app.services.dataset_cache import DatasetCache
from app.services.investigation_controller import ControllerRequest, InvestigationController
from app.services.model_service import ModelService
from app.storage.repositories import DatasetRepository, InvestigationRepository


class InvestigationService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        cache: DatasetCache,
        explainer: ExplanationGenerator,
    ) -> None:
        self._session = session
        self._settings = settings
        self._cache = cache
        self._explainer = explainer
        self._alerts = AlertService(session, settings, cache)
        self._models = ModelService(session, settings, cache)
        self._datasets = DatasetRepository(session)
        self._repository = InvestigationRepository(session)

    def run(
        self,
        *,
        alert_id: str,
        model_id: str,
        condition: ExperimentalCondition,
        generate_explanation: bool = True,
    ) -> InvestigationRecord:
        alert = self._alerts.context_for(alert_id)
        model_row, predictor = self._models.load_predictor(model_id)
        store = None
        if alert.dataset_id and alert.evidence_id:
            dataset = self._datasets.get(alert.dataset_id)
            if dataset is not None:
                store = self._cache.store(
                    dataset.id,
                    Path(dataset.artifact_path),
                    dataset.content_hash,
                    self._settings.artifact_dir,
                    split=alert.split,
                    max_records=self._settings.max_evidence_per_action,
                    temporal_window_seconds=self._settings.temporal_window_seconds,
                )
        retriever = DatasetEvidenceRetriever(
            store,
            max_records=self._settings.max_evidence_per_action,
            oracle_max_records=self._settings.oracle_max_evidence,
        )
        policy_config = PolicyConfig(
            finalize_confidence=self._settings.finalize_confidence,
            review_confidence=self._settings.review_confidence,
            max_records=self._settings.max_evidence_per_action,
        )
        controller = InvestigationController(
            matcher=PatternMatcher(predictor),
            retriever=retriever,
            policy=RequeryPolicy(policy_config),
            explainer=self._explainer,
            repository=self._repository,
            policy_config=policy_config,
        )
        limitations = tuple(predictor.metadata.get("limitations", []))
        return controller.run(
            ControllerRequest(
                alert=alert,
                condition=condition,
                model_id=model_row.id,
                model_name=model_row.name,
                model_version=model_row.version,
                dataset_version=predictor.metadata.get("dataset_version"),
                max_requery_rounds=self._settings.max_requery_rounds,
                generate_explanation=generate_explanation,
                allowed_features=tuple(predictor.metadata.get("feature_names", [])),
                known_limitations=limitations,
            )
        )

    def get(self, investigation_id: str) -> InvestigationRecord:
        from app.core.exceptions import NotFoundError

        record = self._repository.get(investigation_id)
        if record is None:
            raise NotFoundError(f"Investigation {investigation_id} was not found.")
        return record
