"""Train, load, and evaluate the logistic baseline."""

from __future__ import annotations

import logging
import time
from uuid import uuid4

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, VerityError
from app.core.logging import log_event
from app.core.timeutil import utcnow
from app.evaluation.calibration import calibration_report
from app.evaluation.classification import classification_report
from app.models.artifacts.store import load_artifact, save_artifact
from app.models.baseline.train import train_baseline
from app.models.prediction.service import PredictionService
from app.schemas.prediction import EvaluationReport, ModelResponse
from app.services.dataset_cache import DatasetCache
from app.storage.repositories import DatasetRepository, ModelRepository
from app.storage.tables import ModelTable

logger = logging.getLogger(__name__)


class ModelService:
    def __init__(self, session: Session, settings: Settings, cache: DatasetCache) -> None:
        self._session = session
        self._settings = settings
        self._cache = cache
        self._models = ModelRepository(session)
        self._datasets = DatasetRepository(session)

    def train(self, *, dataset_id: str, name: str, seed: int, calibration: str) -> ModelResponse:
        started = time.perf_counter()
        try:
            return self._train(
                dataset_id=dataset_id,
                name=name,
                seed=seed,
                calibration=calibration,
                started=started,
            )
        except VerityError as exc:
            log_event(
                logger,
                "model_training",
                level=logging.WARNING,
                category="expected",
                outcome=exc.code,
                dataset_id=dataset_id,
                calibration=calibration,
                seed=seed,
                duration_ms=(time.perf_counter() - started) * 1000.0,
            )
            raise

    def _train(
        self,
        *,
        dataset_id: str,
        name: str,
        seed: int,
        calibration: str,
        started: float,
    ) -> ModelResponse:
        dataset = self._datasets.get(dataset_id)
        if dataset is None:
            raise NotFoundError(f"Dataset {dataset_id} was not found.")
        frame, metadata = self._cache.load(
            dataset.id,
            _path(dataset.artifact_path),
            dataset.content_hash,
            self._settings.artifact_dir,
        )
        trained = train_baseline(
            frame,
            candidate_features=list(metadata["numeric_features"]),
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            split_strategy=metadata["split"]["split_strategy"],
            limitations=list(metadata.get("limitations", [])),
            seed=seed,
            calibration=calibration,
            model_name=name,
        )
        model_id = str(uuid4())
        artifact_path = self._settings.artifact_dir / "models" / f"{model_id}.joblib"
        trained.metadata["version"] = "1"
        payload = {
            "pipeline": trained.pipeline,
            "calibrator": trained.calibrator,
            "metadata": trained.metadata,
        }
        digest = save_artifact(artifact_path, payload)
        version = f"1.{digest[:12]}"
        row = ModelTable(
            id=model_id,
            name=name,
            version=version,
            dataset_id=dataset.id,
            algorithm="logistic_regression",
            calibration_method=calibration,
            artifact_path=str(artifact_path),
            artifact_sha256=digest,
            metadata_json=_public_metadata(trained.metadata),
            metrics_json=trained.metrics,
            created_at=utcnow(),
        )
        self._models.add(row)
        metrics = trained.metrics
        log_event(
            logger,
            "model_training",
            category="expected",
            outcome="ok",
            model_id=model_id,
            dataset_id=dataset.id,
            calibration=calibration,
            seed=seed,
            algorithm=row.algorithm,
            n_train=metrics.get("n_train"),
            n_validation=metrics.get("n_validation"),
            n_test=metrics.get("n_test"),
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
        return _to_response(row)

    def evaluate(self, model_id: str, split: str) -> EvaluationReport:
        row = self._require(model_id)
        dataset = self._datasets.get(row.dataset_id)
        if dataset is None:
            raise NotFoundError(f"Dataset {row.dataset_id} was not found.")
        artifact = load_artifact(
            _path(row.artifact_path),
            self._settings.artifact_dir,
            expected_sha256=row.artifact_sha256,
            model_id=row.id,
        )
        frame, _metadata = self._cache.load(
            dataset.id,
            _path(dataset.artifact_path),
            dataset.content_hash,
            self._settings.artifact_dir,
        )
        subset = frame.loc[frame["split"] == split]
        if subset.empty:
            raise NotFoundError(f"Split '{split}' has no rows for dataset {dataset.id}.")
        predictor = PredictionService(artifact)
        labels = []
        predicted = []
        calibrated = []
        raw = []
        feature_names = list(artifact["metadata"]["feature_names"])
        for record in subset.to_dict(orient="records"):
            features = _feature_map(record, feature_names)
            result = predictor.predict(features)
            labels.append(record["label_binary"])
            predicted.append(result.predicted_label)
            if result.calibrated_probabilities:
                calibrated.append(result.calibrated_probabilities["MALICIOUS"])
            if result.raw_scores:
                raw.append(result.raw_scores["MALICIOUS"])
        y_true = np.array([1 if label == "MALICIOUS" else 0 for label in labels])
        warning = None
        if split == "train":
            warning = "These scores are on the training split and are not an evaluation of generalization."
        return EvaluationReport(
            model_id=row.id,
            model_version=row.version,
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            split=split,
            warning=warning,
            classification=classification_report(np.array(labels), np.array(predicted)),
            calibration=calibration_report(
                y_true,
                np.array(calibrated, dtype=float),
                np.array(raw, dtype=float),
                row.calibration_method,
            ),
            limitations=list(artifact["metadata"].get("limitations", [])),
        )

    def list(self, limit: int, offset: int) -> tuple[list[ModelResponse], int]:
        rows, total = self._models.list(limit, offset)
        return [_to_response(row) for row in rows], total

    def get(self, model_id: str) -> ModelResponse:
        return _to_response(self._require(model_id))

    def load_predictor(self, model_id: str) -> tuple[ModelTable, PredictionService]:
        row = self._require(model_id)
        artifact = load_artifact(
            _path(row.artifact_path),
            self._settings.artifact_dir,
            expected_sha256=row.artifact_sha256,
            model_id=row.id,
        )
        artifact["metadata"]["version"] = row.version
        return row, PredictionService(artifact)

    def _require(self, model_id: str) -> ModelTable:
        row = self._models.get(model_id)
        if row is None:
            raise NotFoundError(f"Model {model_id} was not found.")
        return row


def _path(value: str):
    from pathlib import Path

    return Path(value)


def _feature_map(record: dict, names: list[str]) -> dict[str, float | None]:
    features: dict[str, float | None] = {}
    for name in names:
        value = record.get(name)
        if value is None or (isinstance(value, float) and np.isnan(value)):
            features[name] = None
        else:
            features[name] = float(value)
    return features


def _public_metadata(metadata: dict) -> dict:
    hidden = {"pipeline"}
    return {key: value for key, value in metadata.items() if key not in hidden}


def _to_response(row: ModelTable) -> ModelResponse:
    metadata = row.metadata_json or {}
    return ModelResponse(
        model_id=row.id,
        name=row.name,
        version=row.version,
        dataset_id=row.dataset_id,
        dataset_version=metadata.get("dataset_version", ""),
        algorithm=row.algorithm,
        calibration_method=row.calibration_method,
        artifact_sha256=row.artifact_sha256,
        feature_names=list(metadata.get("feature_names", [])),
        split_strategy=metadata.get("split_strategy", ""),
        limitations=list(metadata.get("limitations", [])),
        metrics=row.metrics_json or {},
        created_at=row.created_at.isoformat(),
    )
