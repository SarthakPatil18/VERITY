"""Apply the baseline classifier to the alert flow only."""

from __future__ import annotations

from collections.abc import Mapping

from app.core.security import reject_forbidden_feature_keys
from app.schemas.prediction import PredictionResult


class PatternMatcher:
    def __init__(self, predictor) -> None:
        self._predictor = predictor

    def predict(self, features: Mapping[str, float | None]) -> PredictionResult:
        reject_forbidden_feature_keys(dict(features))
        return self._predictor.predict(features)
