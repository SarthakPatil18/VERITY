"""Save and load model artifacts."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import joblib

from app.core.constants import ARTIFACT_SCHEMA_VERSION
from app.core.exceptions import ModelNotReadyError
from app.core.security import assert_under_root

logger = logging.getLogger(__name__)


def save_artifact(path: Path, payload: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(payload, path)
    return _sha256(path)


def load_artifact(path: Path, artifact_root: Path) -> dict:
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
    try:
        payload = joblib.load(resolved)
    except Exception as exc:
        logger.warning("model artifact load failed: %s", type(exc).__name__)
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
    if "feature_names" not in payload["metadata"]:
        raise ModelNotReadyError("The model artifact does not list its feature names.")
    return payload


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
