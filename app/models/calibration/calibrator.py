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

# Isotonic regression fits a step function. A handful of validation rows is
# enough for the algorithm to run and not enough to keep that step from
# memorizing the split. Platt scaling stays available below this floor.
# These counts are a project guard, not a sample-size theorem.
MIN_ISOTONIC_ROWS = 20
MIN_ISOTONIC_PER_CLASS = 5
# Minority count divided by majority count. Below this, the fit is kept and
# the training metadata records the imbalance. It is not a quality ranking.
ISOTONIC_IMBALANCE_RATIO = 0.2


class ProbabilityCalibrator:
    def __init__(self, method: str, seed: int = 0) -> None:
        if method not in {"sigmoid", "isotonic"}:
            raise CalibrationError("Calibration method must be 'sigmoid' or 'isotonic'.")
        self.method = method
        self.seed = seed
        self.n_rows_ = 0
        self.class_counts_: dict[int, int] = {0: 0, 1: 0}
        self._model: LogisticRegression | IsotonicRegression | None = None

    def fit(self, scores: np.ndarray, y: np.ndarray) -> ProbabilityCalibrator:
        raw = np.asarray(scores, dtype=float).reshape(-1)
        labels = np.asarray(y, dtype=float).reshape(-1)
        if raw.shape[0] != labels.shape[0]:
            raise CalibrationError("Calibration scores and labels have different lengths.")
        if raw.size == 0:
            raise CalibrationError("Calibration received no validation rows.")
        if not np.isfinite(raw).all():
            raise CalibrationError(
                "Calibration scores must be finite. Missing or infinite decision scores were refused."
            )
        if not np.isfinite(labels).all() or not np.array_equal(labels, np.rint(labels)):
            raise CalibrationError("Calibration labels must be finite values of 0 or 1.")
        target = labels.astype(int)
        if not np.isin(target, [0, 1]).all():
            raise CalibrationError("Calibration labels must be 0 or 1.")
        counts = {0: int(np.sum(target == 0)), 1: int(np.sum(target == 1))}
        if min(counts.values()) == 0:
            raise CalibrationError(
                "The validation split contains one class, so calibration cannot be fit."
            )
        if self.method == "isotonic" and (
            raw.shape[0] < MIN_ISOTONIC_ROWS or min(counts.values()) < MIN_ISOTONIC_PER_CLASS
        ):
            raise CalibrationError(
                "Isotonic calibration needs at least "
                f"{MIN_ISOTONIC_ROWS} validation rows and at least "
                f"{MIN_ISOTONIC_PER_CLASS} rows of each class. "
                f"Received {int(raw.shape[0])} rows with class counts "
                f"{counts[0]} and {counts[1]}."
            )
        if self.method == "sigmoid":
            model = LogisticRegression(solver="lbfgs", max_iter=500, random_state=self.seed)
            model.fit(raw.reshape(-1, 1), target)
            self._model = model
        else:
            kwargs: dict[str, object] = {
                "out_of_bounds": "clip",
                "increasing": True,
                "y_min": 0.0,
                "y_max": 1.0,
            }
            if "random_state" in inspect.signature(IsotonicRegression.__init__).parameters:
                kwargs["random_state"] = self.seed
            model = IsotonicRegression(**kwargs)  # type: ignore[arg-type]
            model.fit(raw, target)
            self._model = model
        self.n_rows_ = int(raw.shape[0])
        self.class_counts_ = counts
        return self

    def is_fitted(self) -> bool:
        return self._model is not None and self.n_rows_ > 0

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
            positive = np.clip(np.asarray(self._model.predict(raw), dtype=float), 0.0, 1.0)
            stacked = np.column_stack([1.0 - positive, positive])
        if stacked.size and not np.isfinite(stacked).all():
            raise CalibrationError("The calibrator returned a non-finite probability.")
        if stacked.size and (np.any(stacked < 0.0) or np.any(stacked > 1.0)):
            raise CalibrationError("The calibrator returned a probability outside [0, 1].")
        return stacked
