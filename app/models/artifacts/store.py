"""Save and load model artifacts."""

from __future__ import annotations

import hashlib
import logging
import time
from pathlib import Path

import joblib

from app.core.constants import ARTIFACT_SCHEMA_VERSION
from app.core.exceptions import ModelNotReadyError
from app.core.files import restrict_directory, restrict_file
from app.core.logging import log_event
from app.core.security import assert_under_root
from app.data.columns import is_blocked_model_feature
from app.models.calibration.calibrator import ProbabilityCalibrator

logger = logging.getLogger(__name__)


def save_artifact(path: Path, payload: dict) -> str:
    restrict_directory(path.parent)
    joblib.dump(payload, path)
    restrict_file(path)
    return _sha256(path)


def load_artifact(
    path: Path,
    artifact_root: Path,
    *,
    expected_sha256: str | None = None,
    model_id: str | None = None,
) -> dict:
    started = time.perf_counter()
    try:
        payload = _read_artifact(path, artifact_root, expected_sha256=expected_sha256)
    except ModelNotReadyError as exc:
        cause = exc.__cause__
        log_event(
            logger,
            "model_load",
            level=logging.ERROR,
            category="application_error",
            outcome="model_not_ready",
            exception_type=type(cause).__name__ if cause is not None else "ModelNotReadyError",
            model_id=model_id,
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
        raise
    log_event(
        logger,
        "model_load",
        category="expected",
        outcome="ok",
        model_id=model_id,
        duration_ms=(time.perf_counter() - started) * 1000.0,
    )
    return payload


def _read_artifact(path: Path, artifact_root: Path, *, expected_sha256: str | None) -> dict:
    try:
        resolved = assert_under_root(artifact_root, path)
    except Exception as exc:
        raise ModelNotReadyError(
            "The model artifact path is not inside the artifact directory."
        ) from exc
    if not resolved.is_file():
        raise ModelNotReadyError(
            "No trained model artifact was found. Train a baseline before requesting a prediction."
        )
    digest = _sha256(resolved)
    if expected_sha256 is not None and digest != expected_sha256:
        raise ModelNotReadyError(
            "The model artifact hash does not match the digest stored for this model. "
            "Train the baseline again."
        )
    try:
        payload = joblib.load(resolved)
    except Exception as exc:
        raise ModelNotReadyError(
            "The model artifact could not be loaded. Train the baseline again."
        ) from exc
    if not isinstance(payload, dict) or not {"pipeline", "metadata"}.issubset(payload):
        raise ModelNotReadyError("The model artifact is missing the pipeline or its metadata.")
    version = payload["metadata"].get("artifact_schema_version")
    if version != ARTIFACT_SCHEMA_VERSION:
        raise ModelNotReadyError(
            f"Unsupported model artifact schema {version}. Expected {ARTIFACT_SCHEMA_VERSION}."
        )
    names = payload["metadata"].get("feature_names")
    if not isinstance(names, list) or not names or not all(isinstance(item, str) for item in names):
        raise ModelNotReadyError("The model artifact feature list is empty or malformed.")
    blocked = [item for item in names if is_blocked_model_feature(item)]
    if blocked:
        raise ModelNotReadyError(
            "The model artifact lists identifier or label columns as features: "
            + ", ".join(blocked)
            + "."
        )
    pipeline = payload["pipeline"]
    fitted = getattr(pipeline, "feature_names_in_", None)
    if fitted is not None and list(fitted) != list(names):
        raise ModelNotReadyError(
            "The model artifact feature order does not match the saved pipeline."
        )
    calibrator = payload.get("calibrator")
    if not isinstance(calibrator, ProbabilityCalibrator):
        raise ModelNotReadyError("The model artifact does not contain a fitted calibrator.")
    if not calibrator.is_fitted():
        raise ModelNotReadyError("The model artifact calibrator is not fit.")
    recorded = payload["metadata"].get("calibration_method")
    if recorded != calibrator.method:
        raise ModelNotReadyError(
            "The calibrator method does not match the method stored in the model metadata."
        )
    return payload


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
