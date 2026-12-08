"""Platt scaling and isotonic regression.

The calibrator is fit on validation-set decision scores. It does not refit
the base classifier. Uncalibrated `predict_proba` values stay available so
callers can tell the two apart.
"""

from __future__ import annotations

import inspect

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from app.core.exceptions import CalibrationError


class ProbabilityCalibrator:
    def __init__(self, method: str, seed: int = 0) -> None:
        if method not in {"sigmoid", "isotonic"}:
            raise CalibrationError("Calibration method must be 'sigmoid' or 'isotonic'.")
        self.method = method
        self.seed = seed
        self.n_rows_ = 0
        self._model: LogisticRegression | IsotonicRegression | None = None

    def fit(self, scores: np.ndarray, y: np.ndarray) -> ProbabilityCalibrator:
        target = np.asarray(y).astype(int).reshape(-1)
        raw = np.asarray(scores, dtype=float).reshape(-1)
        if raw.shape[0] != target.shape[0]:
            raise CalibrationError("Calibration scores and labels have different lengths.")
        if raw.size == 0:
            raise CalibrationError("Calibration received no validation rows.")
        if not np.isfinite(raw).all():
            raise CalibrationError(
                "Calibration scores must be finite. Missing or infinite decision scores were refused."
            )
        if len(np.unique(target)) < 2:
            raise CalibrationError(
                "The validation split contains one class, so calibration cannot be fit."
            )
        if self.method == "sigmoid":
            model = LogisticRegression(solver="lbfgs", max_iter=500, random_state=self.seed)
            model.fit(raw.reshape(-1, 1), target)
            self._model = model
        else:
            kwargs: dict[str, object] = {"out_of_bounds": "clip", "y_min": 0.0, "y_max": 1.0}
            if "random_state" in inspect.signature(IsotonicRegression.__init__).parameters:
                kwargs["random_state"] = self.seed
            model = IsotonicRegression(**kwargs)  # type: ignore[arg-type]
            model.fit(raw, target)
            self._model = model
        self.n_rows_ = int(raw.shape[0])
        return self

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        if self._model is None:
            raise CalibrationError("The calibrator has not been fit.")
        raw = np.asarray(scores, dtype=float).reshape(-1)
        if raw.size and not np.isfinite(raw).all():
            raise CalibrationError("Calibration scores must be finite.")
        if isinstance(self._model, LogisticRegression):
            probabilities = self._model.predict_proba(raw.reshape(-1, 1))
            classes = [int(item) for item in self._model.classes_]
            if 0 not in classes or 1 not in classes:
                raise CalibrationError("The calibrator does not contain both classes.")
            benign = probabilities[:, classes.index(0)]
            malicious = probabilities[:, classes.index(1)]
            stacked = np.column_stack([benign, malicious])
        else:
            positive = np.clip(self._model.predict(raw), 0.0, 1.0)
            stacked = np.column_stack([1.0 - positive, positive])
        if stacked.size and not np.isfinite(stacked).all():
            raise CalibrationError("The calibrator returned a non-finite probability.")
        return stacked
