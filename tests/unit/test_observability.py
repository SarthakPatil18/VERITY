"""Structured research logs: one line per event, no secrets or flow text."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.errors import register_exception_handlers
from app.core.exceptions import ExplanationError, ModelNotReadyError
from app.core.logging import log_event
from app.data.frames import load_dataset_frame
from app.models.artifacts.store import load_artifact
from tests.unit.test_controller import (
    Predictor,
    Retriever,
    ScriptedPolicy,
    _controller,
    _evidence,
    _prediction,
    _run,
)


def _events(caplog: pytest.LogCaptureFixture) -> list[dict]:
    found = []
    for record in caplog.records:
        message = record.getMessage()
        if not message.startswith("{"):
            continue
        body = json.loads(message)
        body["_level"] = record.levelno
        found.append(body)
    return found


def _named(events: list[dict], name: str) -> list[dict]:
    return [item for item in events if item.get("event") == name]


def test_log_event_drops_secrets_and_evidence(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("verity.observability.test")
    secret = "sk-" + ("a" * 20)
    with caplog.at_level(logging.INFO, logger="verity.observability.test"):
        log_event(
            logger,
            "dataset_ingestion",
            category="expected",
            outcome="ok",
            dataset_id="synthetic",
            duration_ms=1.5,
            api_key=secret,
            evidence=[{"source_ip": "10.9.9.9", "features": {"flow_duration": 1}}],
            features={"flow_duration": 4.0},
            source_ip="10.9.9.9",
            note="postgresql://user:s3cret@localhost/db",
        )
    events = _named(_events(caplog), "dataset_ingestion")
    assert len(events) == 1
    body = events[0]
    assert body["dataset_id"] == "synthetic"
    assert body["duration_ms"] == 1.5
    assert body["category"] == "expected"
    rendered = caplog.text
    assert "10.9.9.9" not in rendered
    assert "flow_duration" not in rendered
    assert secret not in rendered
    assert "s3cret" not in rendered
    assert "[REDACTED]" in rendered
    assert "evidence" not in body
    assert "api_key" not in body


def test_requery_rounds_and_needs_review_are_one_line_each(
    caplog: pytest.LogCaptureFixture,
) -> None:
    retriever = Retriever(
        {
            "same_source_ip": [_evidence("s", "same_source_ip", "same_source_ip")],
            "same_destination_ip": [_evidence("d", "same_destination_ip", "same_destination_ip")],
        }
    )
    controller, _repo = _controller(
        Predictor(_prediction(0.7)),
        retriever,
        policy=ScriptedPolicy(
            ["same_source_ip", "same_destination_ip", "same_source_ip", "same_destination_ip"]
        ),
    )
    with caplog.at_level(logging.INFO, logger="app.services.investigation_controller"):
        record = _run(controller, rounds=9)
    assert record.verdict == "NEEDS_REVIEW"
    assert record.requery_rounds == 2
    events = _events(caplog)
    assert len(_named(events, "evidence_retrieval")) == 1
    assert _named(events, "evidence_retrieval")[0]["phase"] == "initial"
    requery = _named(events, "requery")
    assert [item["round"] for item in requery] == [1, 2]
    assert len(_named(events, "prediction")) == 1
    assert len(_named(events, "verdict_persisted")) == 1
    assert len(_named(events, "explanation_generated")) == 1
    assert len(_named(events, "investigation_completed")) == 1
    review = _named(events, "needs_review")
    assert len(review) == 1
    assert review[0]["_level"] == logging.INFO
    assert review[0]["category"] == "expected"
    assert review[0]["investigation_id"] == record.investigation_id
    completed = _named(events, "investigation_completed")[0]
    assert completed["duration_ms"] >= 0
    assert completed["requery_rounds"] == 2
    rendered = caplog.text
    assert "10.0.0.8" not in rendered
    assert "10.0.0.1" not in rendered
    assert "total_fwd_packets" not in rendered
    assert not any(item["_level"] >= logging.ERROR for item in events)


def test_explanation_failure_is_not_logged_as_an_application_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class FailingExplainer:
        name = "openai_compatible"

        def generate(self, packet):
            del packet
            raise ExplanationError("The language-model provider request failed.")

    retriever = Retriever({})
    controller, _repo = _controller(
        Predictor(_prediction(0.96)),
        retriever,
        explainer=FailingExplainer(),
    )
    with caplog.at_level(logging.INFO, logger="app.services.investigation_controller"):
        record = _run(controller, condition="ml_baseline")
    assert record.verdict == "MALICIOUS"
    assert record.explanation_error
    events = _events(caplog)
    failed = _named(events, "explanation_failed")
    assert len(failed) == 1
    assert failed[0]["_level"] == logging.WARNING
    assert failed[0]["category"] == "expected"
    assert failed[0]["duration_ms"] >= 0
    assert _named(events, "explanation_generated") == []
    assert len(_named(events, "investigation_completed")) == 1
    assert _named(events, "evidence_retrieval") == []
    assert "provider request failed" not in caplog.text


def test_model_load_failure_is_one_application_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    missing = tmp_path / "models" / "absent.joblib"
    with caplog.at_level(logging.INFO, logger="app.models.artifacts.store"):
        with pytest.raises(ModelNotReadyError):
            load_artifact(missing, tmp_path, model_id="model-1")
    loads = _named(_events(caplog), "model_load")
    assert len(loads) == 1
    assert loads[0]["outcome"] == "model_not_ready"
    assert loads[0]["category"] == "application_error"
    assert loads[0]["model_id"] == "model-1"
    assert loads[0]["_level"] == logging.ERROR
    assert "absent.joblib" not in caplog.text


def test_database_error_log_omits_the_url(caplog: pytest.LogCaptureFixture) -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/down")
    def down() -> None:
        raise OperationalError(
            "SELECT",
            {},
            Exception("postgresql://user:s3cret@localhost/verity"),
        )

    with caplog.at_level(logging.ERROR, logger="app.api.errors"):
        response = TestClient(app).get("/down")
    assert response.status_code == 503
    events = _named(_events(caplog), "database_error")
    assert len(events) == 1
    assert events[0]["category"] == "application_error"
    assert events[0]["exception_type"] == "OperationalError"
    assert "s3cret" not in caplog.text
    assert "localhost" not in caplog.text


def test_ingestion_training_and_investigation_log_once(
    client, settings, synthetic_csv, caplog
) -> None:
    del synthetic_csv
    with caplog.at_level(logging.INFO):
        created = client.post(
            "/api/v1/datasets/synthetic/ingest",
            json={"relative_path": "cicids/sample.csv", "name": "CICIDS2017", "seed": 42},
        )
        assert created.status_code == 201, created.text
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
        frame = load_dataset_frame(settings.artifact_dir, "synthetic")
        evidence_id = str(frame.loc[frame["split"] == "test", "evidence_id"].iloc[0])
        alert = client.post(
            "/api/v1/alerts",
            json={"dataset_id": "synthetic", "evidence_id": evidence_id},
        )
        assert alert.status_code == 201, alert.text
        investigation = client.post(
            "/api/v1/investigations",
            json={
                "alert_id": alert.json()["alert_id"],
                "model_id": model_id,
                "condition": "investigation_bounded_requery",
            },
        )
        assert investigation.status_code == 201, investigation.text
        experiment = client.post(
            "/api/v1/experiments",
            json={
                "name": "log-smoke",
                "dataset_id": "synthetic",
                "model_id": model_id,
                "condition": "ml_baseline",
                "seed": 7,
                "limit": 1,
            },
        )
        assert experiment.status_code == 201, experiment.text
    events = _events(caplog)
    assert len(_named(events, "dataset_ingestion")) == 1
    assert _named(events, "dataset_ingestion")[0]["outcome"] == "ok"
    assert _named(events, "dataset_ingestion")[0]["rows"] > 0
    training = _named(events, "model_training")
    assert len(training) == 1
    assert training[0]["outcome"] == "ok"
    assert training[0]["duration_ms"] >= 0
    assert training[0]["model_id"] == model_id
    executed = [
        item for item in _named(events, "experiment_execution") if item["outcome"] == "completed"
    ]
    assert len(executed) == 1
    assert executed[0]["experiment_id"] == experiment.json()["experiment_id"]
    assert executed[0]["n_cohort"] == 1
    rendered = caplog.text
    assert "10.0.0.8" not in rendered
    assert "10.1.0." not in rendered
    assert "sample.csv" not in rendered
    investigation_id = investigation.json()["investigation_id"]
    matched = [
        item
        for item in _named(events, "investigation_completed")
        if item["investigation_id"] == investigation_id
    ]
    assert len(matched) == 1
    assert any(
        item.get("event") == "prediction" and item.get("investigation_id") == investigation_id
        for item in events
    )
