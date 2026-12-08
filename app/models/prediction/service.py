"""Turn one alert-flow feature map into a typed prediction."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

import numpy as np
import pandas as pd

from app.core.constants import BENIGN_LABEL, MALICIOUS_LABEL
from app.core.exceptions import PredictionInputError
from app.schemas.prediction import PredictionResult


class PredictionService:
    def __init__(self, artifact: dict) -> None:
        self.pipeline = artifact["pipeline"]
        self.calibrator = artifact.get("calibrator")
        self.metadata = artifact["metadata"]
        self.feature_names = list(self.metadata["feature_names"])

    def predict(self, features: Mapping[str, float | None]) -> PredictionResult:
        row = align_features(features, self.feature_names)
        model = self.pipeline.named_steps["model"]
        classes = [int(item) for item in model.classes_]
        raw = self.pipeline.predict_proba(row)[0]
        raw_scores: dict[str, float] = {
            _label(int(label)): float(probability)
            for label, probability in zip(classes, raw, strict=True)
        }
        calibrated_probabilities = None
        is_calibrated = self.calibrator is not None
        if self.calibrator is not None:
            score = float(self.pipeline.decision_function(row)[0])
            calibrated = self.calibrator.predict_proba(np.array([score]))[0]
            calibrated_probabilities = {
                BENIGN_LABEL: float(calibrated[0]),
                MALICIOUS_LABEL: float(calibrated[1]),
            }
            predicted: Literal["BENIGN", "MALICIOUS"] = (
                "MALICIOUS" if calibrated_probabilities[MALICIOUS_LABEL] >= 0.5 else "BENIGN"
            )
            confidence = calibrated_probabilities[predicted]
        else:
            predicted = _label(int(self.pipeline.predict(row)[0]))
            confidence = None
            is_calibrated = False
        return PredictionResult(
            model_name=str(self.metadata.get("model_name", "logistic_baseline")),
            model_version=str(self.metadata.get("version", "1")),
            predicted_label=predicted,
            raw_scores=raw_scores,
            calibrated_confidence=confidence,
            calibrated_probabilities=calibrated_probabilities,
            is_calibrated=is_calibrated,
            feature_contributions=_contributions(self.pipeline, row, self.feature_names),
            algorithm=str(self.metadata.get("algorithm", "logistic_regression")),
        )

    def predict_probability_malicious(self, features: Mapping[str, float | None]) -> float | None:
        result = self.predict(features)
        if result.calibrated_probabilities is None:
            return None
        return result.calibrated_probabilities[MALICIOUS_LABEL]


def align_features(features: Mapping[str, float | None], names: list[str]) -> pd.DataFrame:
    missing = [name for name in names if name not in features]
    if missing:
        raise PredictionInputError(
            "The alert is missing features required by the trained model: "
            + ", ".join(missing)
            + "."
        )
    values: dict[str, float] = {}
    for name in names:
        raw = features[name]
        if raw is None:
            values[name] = np.nan
            continue
        try:
            values[name] = float(raw)
        except (TypeError, ValueError) as exc:
            raise PredictionInputError(f"Feature '{name}' is not numeric.") from exc
    return pd.DataFrame([values], columns=names)


def _contributions(pipeline, row: pd.DataFrame, names: list[str]) -> dict[str, float] | None:
    model = pipeline.named_steps["model"]
    if not hasattr(model, "coef_"):
        return None
    imputed = pipeline.named_steps["imputer"].transform(row)
    scaled = pipeline.named_steps["scaler"].transform(imputed)
    coef = model.coef_.ravel()
    return {name: float(coef[index] * scaled.ravel()[index]) for index, name in enumerate(names)}


def _label(class_index: int) -> Literal["BENIGN", "MALICIOUS"]:
    return "MALICIOUS" if class_index == 1 else "BENIGN"
