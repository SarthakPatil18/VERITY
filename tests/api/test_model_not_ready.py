"""HTTP behavior when a model is missing or its artifact cannot be used.

There is no separate prediction route. Evaluation, investigation, and
experiment creation are the calls that load a model.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import joblib
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.data.frames import load_dataset_frame
from app.models.artifacts.store import save_artifact
from app.models.calibration.calibrator import ProbabilityCalibrator
from app.storage.tables import ExperimentTable, InvestigationTable, ModelTable


def _counts(app) -> tuple[int, int, int]:
    session = app.state.session_factory()
    try:
        investigations = session.scalar(select(func.count()).select_from(InvestigationTable)) or 0
        experiments = session.scalar(select(func.count()).select_from(ExperimentTable)) or 0
        models = session.scalar(select(func.count()).select_from(ModelTable)) or 0
        return int(investigations), int(experiments), int(models)
    finally:
        session.close()


def _artifact_path(app, model_id: str) -> tuple[Path, str]:
    session = app.state.session_factory()
    try:
        row = session.get(ModelTable, model_id)
        assert row is not None
        return Path(row.artifact_path), row.artifact_sha256
    finally:
        session.close()


def _store_hash(app, model_id: str, digest: str) -> None:
    session = app.state.session_factory()
    try:
        row = session.get(ModelTable, model_id)
        assert row is not None
        row.artifact_sha256 = digest
        session.commit()
    finally:
        session.close()


def _assert_error(response, status: int, code: str, message: str, secret: str) -> None:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert message in body["error"]["message"]
    assert "Traceback" not in response.text
    assert secret not in response.text
    assert "artifact_path" not in response.text


def test_model_artifact_failures_are_http_errors_without_a_verdict(
    client: TestClient, settings: Settings, synthetic_csv: Path
) -> None:
    del synthetic_csv
    listed = client.get("/api/v1/models")
    assert listed.status_code == 200
    assert listed.json()["total"] == 0
    description = client.get("/openapi.json").json()["paths"]["/api/v1/investigations"]["post"][
        "responses"
    ]["409"]["description"]
    assert "investigation" in description
    assert "evaluate" in description

    missing = client.post(
        "/api/v1/models/evaluate", json={"model_id": "missing-model", "split": "test"}
    )
    _assert_error(missing, 404, "not_found", "missing-model", str(settings.artifact_dir))
    assert _counts(client.app) == (0, 0, 0)

    ingested = client.post(
        "/api/v1/datasets/synthetic/ingest",
        json={"relative_path": "cicids/sample.csv", "name": "synthetic", "seed": 42},
    )
    assert ingested.status_code == 201, ingested.text
    frame = load_dataset_frame(settings.artifact_dir, "synthetic")
    evidence_id = str(frame.loc[frame["split"] == "test", "evidence_id"].iloc[0])
    alert = client.post(
        "/api/v1/alerts", json={"dataset_id": "synthetic", "evidence_id": evidence_id}
    )
    assert alert.status_code == 201, alert.text
    alert_id = alert.json()["alert_id"]
    investigation_body = {
        "alert_id": alert_id,
        "model_id": "missing-model",
        "condition": "ml_baseline",
    }
    unknown_investigation = client.post("/api/v1/investigations", json=investigation_body)
    _assert_error(
        unknown_investigation, 404, "not_found", "missing-model", str(settings.artifact_dir)
    )
    unknown_experiment = client.post(
        "/api/v1/experiments",
        json={
            "name": "missing",
            "dataset_id": "synthetic",
            "model_id": "missing-model",
            "condition": "ml_baseline",
            "limit": 1,
        },
    )
    _assert_error(unknown_experiment, 404, "not_found", "missing-model", str(settings.artifact_dir))
    blank_investigation = client.post(
        "/api/v1/investigations", json={**investigation_body, "model_id": ""}
    )
    _assert_error(
        blank_investigation,
        422,
        "invalid_request",
        "Request validation failed.",
        str(settings.artifact_dir),
    )
    long_id = "m" * 65
    long_experiment = client.post(
        "/api/v1/experiments",
        json={
            "name": "too-long",
            "dataset_id": "synthetic",
            "model_id": long_id,
            "condition": "ml_baseline",
            "limit": 1,
        },
    )
    _assert_error(
        long_experiment,
        422,
        "invalid_request",
        "Request validation failed.",
        str(settings.artifact_dir),
    )
    empty_evaluate = client.post("/api/v1/models/evaluate", json={"model_id": "", "split": "test"})
    _assert_error(empty_evaluate, 404, "not_found", "was not found", str(settings.artifact_dir))
    assert _counts(client.app) == (0, 0, 0)

    trained = client.post(
        "/api/v1/models/train",
        json={
            "dataset_id": "synthetic",
            "name": "logistic_baseline",
            "seed": 42,
            "calibration": "sigmoid",
        },
    )
    assert trained.status_code == 201, trained.text
    model_id = trained.json()["model_id"]
    path, digest = _artifact_path(client.app, model_id)
    original = path.read_bytes()
    loaded = joblib.load(path)
    investigation_body["model_id"] = model_id
    experiment_body = {
        "name": "broken",
        "dataset_id": "synthetic",
        "model_id": model_id,
        "condition": "ml_baseline",
        "limit": 1,
    }

    path.unlink()
    for response in (
        client.post("/api/v1/models/evaluate", json={"model_id": model_id, "split": "test"}),
        client.post("/api/v1/investigations", json=investigation_body),
        client.post("/api/v1/experiments", json=experiment_body),
    ):
        _assert_error(
            response,
            409,
            "model_not_ready",
            "No trained model artifact was found",
            str(path),
        )
    assert _counts(client.app) == (0, 0, 1)

    path.write_bytes(original[:-1] + bytes([original[-1] ^ 0x01]))
    tampered = client.post("/api/v1/models/evaluate", json={"model_id": model_id, "split": "test"})
    _assert_error(tampered, 409, "model_not_ready", "hash does not match", str(path))

    path.write_bytes(b"not a joblib model")
    _store_hash(client.app, model_id, hashlib.sha256(path.read_bytes()).hexdigest())
    corrupt = client.post("/api/v1/investigations", json=investigation_body)
    _assert_error(corrupt, 409, "model_not_ready", "could not be loaded", str(path))
    assert _counts(client.app) == (0, 0, 1)

    incompatible = {
        "pipeline": loaded["pipeline"],
        "calibrator": loaded["calibrator"],
        "metadata": {**loaded["metadata"], "feature_names": ["source_ip"]},
    }
    _store_hash(client.app, model_id, save_artifact(path, incompatible))
    rejected = client.post("/api/v1/models/evaluate", json={"model_id": model_id, "split": "test"})
    _assert_error(rejected, 409, "model_not_ready", "identifier or label", str(path))

    names = list(loaded["metadata"]["feature_names"])
    assert len(names) > 1
    reordered = {
        "pipeline": loaded["pipeline"],
        "calibrator": loaded["calibrator"],
        "metadata": {**loaded["metadata"], "feature_names": list(reversed(names))},
    }
    _store_hash(client.app, model_id, save_artifact(path, reordered))
    order = client.post("/api/v1/investigations", json=investigation_body)
    _assert_error(order, 409, "model_not_ready", "feature order does not match", str(path))

    wrong_schema = {
        "pipeline": loaded["pipeline"],
        "calibrator": loaded["calibrator"],
        "metadata": {**loaded["metadata"], "artifact_schema_version": 99},
    }
    _store_hash(client.app, model_id, save_artifact(path, wrong_schema))
    schema = client.post("/api/v1/models/evaluate", json={"model_id": model_id, "split": "test"})
    _assert_error(schema, 409, "model_not_ready", "Unsupported model artifact schema", str(path))

    unfitted = {
        "pipeline": loaded["pipeline"],
        "calibrator": ProbabilityCalibrator("sigmoid", seed=1),
        "metadata": loaded["metadata"],
    }
    _store_hash(client.app, model_id, save_artifact(path, unfitted))
    bare = client.post("/api/v1/experiments", json=experiment_body)
    _assert_error(bare, 409, "model_not_ready", "calibrator is not fit", str(path))

    mismatched = {
        "pipeline": loaded["pipeline"],
        "calibrator": loaded["calibrator"],
        "metadata": {**loaded["metadata"], "calibration_method": "isotonic"},
    }
    _store_hash(client.app, model_id, save_artifact(path, mismatched))
    mismatch = client.post("/api/v1/models/evaluate", json={"model_id": model_id, "split": "test"})
    _assert_error(mismatch, 409, "model_not_ready", "does not match the method", str(path))
    assert _counts(client.app) == (0, 0, 1)
    assert client.get("/api/v1/models").json()["total"] == 1

    path.write_bytes(original)
    _store_hash(client.app, model_id, digest)
    evaluated = client.post("/api/v1/models/evaluate", json={"model_id": model_id, "split": "test"})
    assert evaluated.status_code == 200, evaluated.text
    report = evaluated.json()
    assert report["model_id"] == model_id
    assert report["split"] == "test"
    assert report["classification"]["confusion_matrix_labels"] == ["BENIGN", "MALICIOUS"]
    assert "error" not in report
    created = client.post("/api/v1/investigations", json=investigation_body)
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["verdict"] in {"BENIGN", "MALICIOUS", "NEEDS_REVIEW"}
    assert record["status"] == "COMPLETED"
    assert "label_binary" not in created.text
    investigations, experiments, models = _counts(client.app)
    assert investigations == 1
    assert experiments == 0
    assert models == 1
    assert str(path) not in created.text
