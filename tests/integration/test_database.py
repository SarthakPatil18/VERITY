"""SQLite sessions, constraints, and concurrent writes.

PostgreSQL is not started in this environment. These checks use a file-backed
SQLite database, which enforces the foreign keys the application turns on.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.timeutil import utcnow
from app.storage.database import create_session_factory, session_scope
from app.storage.tables import (
    AlertTable,
    Base,
    DatasetTable,
    ExperimentTable,
    InvestigationTable,
    ModelTable,
)


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'verity.db'}",
        artifact_dir=tmp_path / "artifacts",
        data_dir=tmp_path / "data",
        log_dir=tmp_path / "logs",
        auto_create_tables=False,
    )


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


def test_sqlite_enforces_foreign_keys_and_rolls_back(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    engine, factory = create_session_factory(settings)
    Base.metadata.create_all(engine)
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
    session = factory()
    session.add(_model("m1", "missing-dataset"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    assert session.get(ModelTable, "m1") is None
    session.close()
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_session_scope_closes_and_discards_a_failed_write(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with pytest.raises(RuntimeError):
        with session_scope(settings) as session:
            session.add(_dataset("d1"))
            raise RuntimeError("stop before commit")
    with session_scope(settings) as session:
        assert session.get(DatasetTable, "d1") is None


def test_investigation_and_experiment_survive_a_new_session(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    engine, factory = create_session_factory(settings)
    Base.metadata.create_all(engine)
    started = utcnow()
    session = factory()
    session.add(_dataset("synthetic"))
    session.add(_model("m1", "synthetic"))
    session.commit()
    session.add(
        AlertTable(
            id="a1",
            dataset_id="synthetic",
            evidence_id="e1",
            features_json={"flow_duration": 1.0},
            identity_json={},
            created_at=started,
        )
    )
    session.add(
        InvestigationTable(
            id="i1",
            alert_id="a1",
            status="COMPLETED",
            condition="ml_baseline",
            model_id="m1",
            dataset_id="synthetic",
            verdict="MALICIOUS",
            predicted_label="MALICIOUS",
            calibrated_confidence=0.91,
            requery_rounds=0,
            retrieval_operations=1,
            retrieval_failures=0,
            started_at=started,
            ended_at=started,
        )
    )
    session.add(
        ExperimentTable(
            id="x1",
            name="baseline",
            status="COMPLETED",
            condition="ml_baseline",
            dataset_id="synthetic",
            model_id="m1",
            seed=42,
            config_json={"seed": 42},
            metrics_json={"n_alerts": 1},
            limitations_json=["fixture"],
            investigation_ids_json=["i1"],
            started_at=started,
            ended_at=started,
        )
    )
    session.commit()
    session.close()

    again = factory()
    investigation = again.get(InvestigationTable, "i1")
    experiment = again.get(ExperimentTable, "x1")
    assert investigation is not None
    assert investigation.verdict == "MALICIOUS"
    assert investigation.calibrated_confidence == 0.91
    assert experiment is not None
    assert experiment.metrics_json == {"n_alerts": 1}
    assert experiment.investigation_ids_json == ["i1"]
    again.close()
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_concurrent_sessions_commit_distinct_rows(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    engine, factory = create_session_factory(settings)
    Base.metadata.create_all(engine)

    def insert(index: int) -> None:
        session = factory()
        try:
            session.add(_dataset(f"d{index}"))
            session.commit()
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(insert, range(4)))
    session = factory()
    assert session.get(DatasetTable, "d0") is not None
    assert session.get(DatasetTable, "d3") is not None
    session.close()
    assert engine.pool.checkedout() == 0
    engine.dispose()
