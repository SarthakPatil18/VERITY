"""Platt scaling and isotonic regression.

The calibrator is fit on validation-set decision scores. It does not refit
the base classifier. Uncalibrated `predict_proba` values stay available so
callers can tell the two apart.
"""

from __future__ import annotations

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from app.core.exceptions import CalibrationError


class ProbabilityCalibrator:
    def __init__(self, method: str) -> None:
        if method not in {"sigmoid", "isotonic"}:
            raise CalibrationError("Calibration method must be 'sigmoid' or 'isotonic'.")
        self.method = method
        self._model: LogisticRegression | IsotonicRegression | None = None

    def fit(self, scores: np.ndarray, y: np.ndarray) -> ProbabilityCalibrator:
        target = np.asarray(y).astype(int)
        raw = np.asarray(scores, dtype=float).reshape(-1)
        if len(np.unique(target)) < 2:
            raise CalibrationError(
                "The validation split contains one class, so calibration cannot be fit."
            )
        if self.method == "sigmoid":
            model = LogisticRegression(solver="lbfgs", max_iter=500)
            model.fit(raw.reshape(-1, 1), target)
            self._model = model
        else:
            model = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
            model.fit(raw, target)
            self._model = model
        return self

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        if self._model is None:
            raise CalibrationError("The calibrator has not been fit.")
        raw = np.asarray(scores, dtype=float).reshape(-1)
        if isinstance(self._model, LogisticRegression):
            probabilities = self._model.predict_proba(raw.reshape(-1, 1))
            classes = [int(item) for item in self._model.classes_]
            benign = probabilities[:, classes.index(0)]
            malicious = probabilities[:, classes.index(1)]
            return np.column_stack([benign, malicious])
        positive = np.clip(self._model.predict(raw), 0.0, 1.0)
        return np.column_stack([1.0 - positive, positive])
