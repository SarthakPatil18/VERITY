"""Perturbation test for explanation attributions.

Fidelity Gap is defined by this project, not borrowed from a standard named metric:

    FG = CFI - IFI

IFI is the mean absolute change in calibrated P(MALICIOUS) when each feature
cited by the explanation is replaced, one at a time, by its training-set median.
CFI is the same mean for an equal-sized control set: the non-cited model
features with the smallest absolute logistic-regression coefficients. Ties
break by feature name.

FG < 0 means the cited features move the prediction more than the controls.
A citation is not treated as faithful merely because it names an input column.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from app.core.constants import FIDELITY_GAP_FORMULA, MALICIOUS_LABEL
from app.models.prediction.service import PredictionService

LIMITATIONS = (
    "One-at-a-time replacement ignores feature interactions.",
    "Replacing a feature with its training median can be unrealistic when that median is rare in operation.",
    "Correlated features can move the prediction even when they were not cited.",
    "Control features are ranked by absolute logistic coefficients in scaled space.",
    "The gap is undefined when the model has no calibrated probability or the explanation cites no model feature.",
)


def fidelity_gap(cited_deltas: list[float], control_deltas: list[float]) -> float | None:
    if not cited_deltas or not control_deltas:
        return None
    influential = float(np.mean(cited_deltas))
    control = float(np.mean(control_deltas))
    return control - influential


def evaluate_fidelity(
    predictor: PredictionService,
    features: Mapping[str, float | None],
    cited_features: list[str],
) -> dict:
    metadata = predictor.metadata
    names = list(metadata["feature_names"])
    medians = metadata.get("feature_medians") or {}
    coefficients = metadata.get("coefficients") or {}
    allowed = [name for name in cited_features if name in names]
    if predictor.calibrator is None:
        return _undefined("uncalibrated_model", cited_features)
    if not allowed:
        return _undefined("no_cited_model_features", cited_features)
    original = predictor.predict_probability_malicious(features)
    if original is None:
        return _undefined("uncalibrated_model", cited_features)

    cited = allowed[:8]
    control = _control_features(names, coefficients, set(cited), len(cited))
    if not control:
        return _undefined("no_control_features", cited)

    deltas: dict[str, float] = {}
    for name in [*cited, *control]:
        if name not in medians:
            return _undefined("missing_training_median", cited)
        perturbed = dict(features)
        perturbed[name] = float(medians[name])
        updated = predictor.predict_probability_malicious(perturbed)
        if updated is None:
            return _undefined("uncalibrated_model", cited)
        deltas[name] = abs(float(original) - float(updated))

    cited_deltas = [deltas[name] for name in cited]
    control_deltas = [deltas[name] for name in control]
    gap = fidelity_gap(cited_deltas, control_deltas)
    return {
        "defined": gap is not None,
        "fidelity_gap": gap,
        "influential_feature_impact": float(np.mean(cited_deltas)),
        "control_feature_impact": float(np.mean(control_deltas)),
        "cited_features": cited,
        "control_features": control,
        "deltas": deltas,
        "original_probability_malicious": float(original),
        "undefined_reason": None,
        "formula": FIDELITY_GAP_FORMULA,
        "positive_class": MALICIOUS_LABEL,
        "limitations": list(LIMITATIONS),
    }


def _control_features(
    names: list[str],
    coefficients: dict[str, float],
    cited: set[str],
    count: int,
) -> list[str]:
    pool = [name for name in names if name not in cited]
    pool.sort(key=lambda name: (abs(float(coefficients.get(name, 0.0))), name))
    return pool[:count]


def _undefined(reason: str, cited: list[str]) -> dict:
    return {
        "defined": False,
        "fidelity_gap": None,
        "influential_feature_impact": None,
        "control_feature_impact": None,
        "cited_features": cited,
        "control_features": [],
        "deltas": {},
        "original_probability_malicious": None,
        "undefined_reason": reason,
        "formula": FIDELITY_GAP_FORMULA,
        "positive_class": MALICIOUS_LABEL,
        "limitations": list(LIMITATIONS),
    }
