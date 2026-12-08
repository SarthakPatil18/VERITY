"""Session, rollback, and persistence guarantees.

These tests use the SQLite files the suite already opens. They do not start
PostgreSQL.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.agents.explanation.generator import ExplanationGenerator
from app.agents.pattern_matching.matcher import PatternMatcher
from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
from app.api.deps import get_db
from app.core.exceptions import ConflictError, RetrievalFailed
from app.core.timeutil import utcnow
from app.data.frames import load_dataset_frame
from app.integrations.llm.template import TemplateExplanationProvider
from app.main import create_app
from app.schemas.alert import AlertContext
from app.schemas.investigation import InvestigationRecord
from app.services.investigation_controller import ControllerRequest, InvestigationController
from app.storage.database import create_session_factory
from app.storage.repositories import (
    DatasetRepository,
    ExperimentRepository,
    InvestigationRepository,
)
from app.storage.tables import (
    AlertTable,
    Base,
    DatasetTable,
    ExperimentTable,
    InvestigationTable,
    ModelTable,
)


def _open(settings):
    engine, factory = create_session_factory(settings)
    Base.metadata.create_all(engine)
    return engine, factory


def _dataset(dataset_id: str) -> DatasetTable:
    now = utcnow()
    return DatasetTable(
        id=dataset_id,
        name="fixture",
        version="v",
        source="test",
        status="ingested",
        content_hash="a" * 64,
        split_strategy="row",
        artifact_path="artifacts/datasets/flows.csv",
        metadata_json={"note": "fixture"},
        created_at=now,
        updated_at=now,
    )


def _model(model_id: str, dataset_id: str) -> ModelTable:
    return ModelTable(
        id=model_id,
        name="logistic_baseline",
        version="1",
        dataset_id=dataset_id,
        algorithm="logistic_regression",
        calibration_method="sigmoid",
        artifact_path="artifacts/models/model.joblib",
        artifact_sha256="b" * 64,
        metadata_json={},
        metrics_json={},
        created_at=utcnow(),
    )


def _alert(alert_id: str, dataset_id: str) -> AlertTable:
    return AlertTable(
        id=alert_id,
        dataset_id=dataset_id,
        evidence_id="e1",
        features_json={"flow_duration": 1.0},
        identity_json={},
        created_at=utcnow(),
    )


def _experiment(experiment_id: str, fingerprint: str | None) -> ExperimentTable:
    return ExperimentTable(
        id=experiment_id,
        name="baseline",
        status="RUNNING",
        condition="ml_baseline",
        dataset_id="synthetic",
        model_id="m1",
        seed=42,
        run_fingerprint=fingerprint,
        config_json={"run_fingerprint": fingerprint},
        started_at=utcnow(),
    )


def _request(alert_id: str) -> ControllerRequest:
    return ControllerRequest(
        alert=AlertContext(
            alert_id=alert_id,
            features={"total_fwd_packets": 4.0},
            evidence_id="alert",
            dataset_id="synthetic",
        ),
        condition="investigation_no_requery",
        model_id=None,
        model_name="logistic_baseline",
        model_version="1",
        dataset_version="v",
        max_requery_rounds=0,
        generate_explanation=False,
        allowed_features=(),
    )


class _MissingFlow:
    def initial(self, alert: AlertContext):
        raise RetrievalFailed("The alert flow is not in the evidence store.")

    def neighborhood(self, *_args, **_kwargs):
        raise RetrievalFailed("The alert flow is not in the evidence store.")


class _Boom:
    def initial(self, alert: AlertContext):
        raise RuntimeError("secret-token /tmp/hidden")


def _controller(session, retriever) -> InvestigationController:
    config = PolicyConfig()
    return InvestigationController(
        matcher=PatternMatcher(object()),
        retriever=retriever,
        policy=RequeryPolicy(config),
        explainer=ExplanationGenerator(TemplateExplanationProvider()),
        repository=InvestigationRepository(session),
        policy_config=config,
    )


def test_request_session_rolls_back_a_bad_foreign_key_and_closes(settings) -> None:
    engine, factory = _open(settings)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(session_factory=factory)))
    generator = get_db(request)  # type: ignore[arg-type]
    session = next(generator)
    session.add(_model("m1", "missing-dataset"))
    with pytest.raises(IntegrityError):
        next(generator)
    assert engine.pool.checkedout() == 0
    again = factory()
    assert again.get(ModelTable, "m1") is None
    again.close()
    engine.dispose()


def test_investigation_foreign_key_does_not_leave_a_row(settings) -> None:
    engine, factory = _open(settings)
    session = factory()
    repository = InvestigationRepository(session)
    with pytest.raises(IntegrityError):
        repository.start("i1", "missing-alert", "ml_baseline", utcnow(), None, None)
    session.rollback()
    assert session.get(InvestigationTable, "i1") is None
    session.close()
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_duplicate_dataset_insert_is_a_conflict_and_keeps_the_first_row(settings) -> None:
    engine, factory = _open(settings)

    def insert(index: int) -> str:
        session = factory()
        try:
            DatasetRepository(session).add(_dataset("shared"))
            return "stored"
        except ConflictError:
            return "conflict"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(insert, range(2)))
    assert sorted(outcomes) == ["conflict", "stored"]
    session = factory()
    assert session.get(DatasetTable, "shared") is not None
    session.close()
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_duplicate_experiment_fingerprint_conflicts_and_a_failed_run_can_retry(settings) -> None:
    engine, factory = _open(settings)
    session = factory()
    session.add(_dataset("synthetic"))
    session.add(_model("m1", "synthetic"))
    session.commit()
    repository = ExperimentRepository(session)
    repository.add(_experiment("x1", "abc"))
    with pytest.raises(ConflictError, match="left unchanged"):
        repository.add(_experiment("x2", "abc"))
    failed = session.get(ExperimentTable, "x1")
    assert failed is not None
    failed.status = "FAILED"
    failed.run_fingerprint = None
    failed.error_message = "The experiment stopped on an unexpected error."
    repository.save(failed)
    repository.add(_experiment("x3", "abc"))
    session.close()
    again = factory()
    assert again.get(ExperimentTable, "x2") is None
    assert again.get(ExperimentTable, "x1").status == "FAILED"
    assert again.get(ExperimentTable, "x1").run_fingerprint is None
    assert again.get(ExperimentTable, "x3").status == "RUNNING"
    again.close()
    engine.dispose()


def test_explanation_commit_does_not_replace_a_persisted_verdict(settings) -> None:
    engine, factory = _open(settings)
    session = factory()
    session.add(_dataset("synthetic"))
    session.commit()
    session.add(_alert("a1", "synthetic"))
    session.commit()
    repository = InvestigationRepository(session)
    repository.start("i1", "a1", "ml_baseline", utcnow(), None, "synthetic")
    repository.save_verdict(
        InvestigationRecord(
            investigation_id="i1",
            alert_id="a1",
            status="VERDICT_RECORDED",
            condition="ml_baseline",
            verdict="MALICIOUS",
            predicted_label="MALICIOUS",
            raw_scores={"BENIGN": 0.2, "MALICIOUS": 0.8},
            calibrated_confidence=0.8,
            calibrated_probabilities={"BENIGN": 0.2, "MALICIOUS": 0.8},
            is_calibrated=True,
            decision_reason="baseline_classifier",
            started_at=utcnow(),
        )
    )
    dirty = session.get(InvestigationTable, "i1")
    assert dirty is not None
    dirty.verdict = "BENIGN"
    dirty.raw_scores_json = {"BENIGN": 1.0, "MALICIOUS": 0.0}
    repository.save_explanation_error("i1", "provider down")
    dirty.verdict = "BENIGN"
    repository.mark_completed(
        "i1", utcnow(), 3.0, [{"state": "COMPLETED", "at": utcnow().isoformat()}]
    )
    session.close()
    again = factory()
    stored = again.get(InvestigationTable, "i1")
    assert stored is not None
    assert stored.status == "COMPLETED"
    assert stored.verdict == "MALICIOUS"
    assert stored.raw_scores_json == {"BENIGN": 0.2, "MALICIOUS": 0.8}
    assert stored.explanation_error == "provider down"
    assert stored.explanation_json is None
    again.close()
    engine.dispose()


def test_retrieval_failure_is_committed_and_an_unexpected_error_is_recorded(settings) -> None:
    engine, factory = _open(settings)
    session = factory()
    session.add(_dataset("synthetic"))
    session.commit()
    session.add(_alert("a1", "synthetic"))
    session.commit()
    record = _controller(session, _MissingFlow()).run(_request("a1"))
    assert record.verdict == "NEEDS_REVIEW"
    assert record.error_code == "retrieval_failure"
    session.close()
    again = factory()
    stored = again.get(InvestigationTable, record.investigation_id)
    assert stored is not None
    assert stored.status == "COMPLETED"
    assert stored.verdict == "NEEDS_REVIEW"
    assert stored.error_code == "retrieval_failure"
    again.close()

    failed = factory()
    with pytest.raises(RuntimeError, match="secret-token"):
        _controller(failed, _Boom()).run(_request("a1"))
    failed.close()
    check = factory()
    interrupted = [
        row
        for row in check.scalars(select(InvestigationTable))
        if row.error_code == "investigation_interrupted"
    ]
    assert len(interrupted) == 1
    assert interrupted[0].verdict is None
    assert interrupted[0].status == "CREATED"
    assert interrupted[0].error_message == (
        "The investigation stopped before a verdict was recorded."
    )
    assert "secret-token" not in (interrupted[0].error_message or "")
    check.close()
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_shutdown_disposes_the_engine_and_a_failed_request_closes_its_session(
    client: TestClient, settings, synthetic_csv, monkeypatch
) -> None:
    del synthetic_csv
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"
    ingested = client.post(
        "/api/v1/datasets/synthetic/ingest",
        json={"relative_path": "cicids/sample.csv", "name": "synthetic", "seed": 42},
    )
    assert ingested.status_code == 201, ingested.text
    frame = load_dataset_frame(settings.artifact_dir, "synthetic")
    evidence_id = str(frame.loc[frame["split"] == "test", "evidence_id"].iloc[0])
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
    alert = client.post(
        "/api/v1/alerts", json={"dataset_id": "synthetic", "evidence_id": evidence_id}
    )
    assert alert.status_code == 201, alert.text

    def explode(self, *args, **kwargs):
        del self, args, kwargs
        raise RuntimeError("secret-token /tmp/hidden")

    monkeypatch.setattr(InvestigationController, "_run_opened", explode)
    response = client.post(
        "/api/v1/investigations",
        json={
            "alert_id": alert.json()["alert_id"],
            "model_id": trained.json()["model_id"],
            "condition": "ml_baseline",
        },
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret-token" not in response.text
    assert "Traceback" not in response.text
    engine = client.app.state.engine
    session = client.app.state.session_factory()
    try:
        rows = list(session.scalars(select(InvestigationTable)))
    finally:
        session.close()
    assert len(rows) == 1
    assert rows[0].error_code == "investigation_interrupted"
    assert rows[0].verdict is None
    assert engine.pool.checkedout() == 0


def test_application_shutdown_disposes_the_engine(settings) -> None:
    app = create_app(settings)
    original = app.state.engine.pool
    with TestClient(app) as client:
        assert client.get("/api/v1/health/ready").status_code == 200
        assert app.state.engine.pool is original
        assert app.state.engine.pool.checkedout() == 0
    assert app.state.engine.pool is not original
    assert app.state.engine.pool.checkedout() == 0
