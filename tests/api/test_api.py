"""HTTP contracts, including invalid input and missing resources."""

from __future__ import annotations

from app.data.frames import load_dataset_frame


def _ingest(client, settings) -> dict:
    response = client.post(
        "/api/v1/datasets/synthetic/ingest",
        json={"relative_path": "cicids/sample.csv", "name": "CICIDS2017", "seed": 42},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"]
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    assert "database" not in live.json()
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"


def test_cross_site_post_is_rejected_and_get_is_not(client) -> None:
    rejected = client.post("/api/v1/alerts", headers={"Sec-Fetch-Site": "cross-site"}, json={})
    assert rejected.status_code == 403
    allowed = client.get("/api/v1/health", headers={"Sec-Fetch-Site": "cross-site"})
    assert allowed.status_code == 200
    same = client.post(
        "/api/v1/alerts",
        headers={"Sec-Fetch-Site": "same-origin"},
        json={"features": {"flow_duration": 1.0}},
    )
    assert same.status_code == 201


def test_dataset_model_alert_investigation_and_experiment(client, settings, synthetic_csv) -> None:
    del synthetic_csv
    dataset = _ingest(client, settings)
    assert dataset["dataset_id"] == "synthetic"
    assert dataset["status"] == "ingested"
    listed = client.get("/api/v1/datasets")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    status = client.get("/api/v1/datasets/synthetic/status")
    assert status.status_code == 200
    missing = client.get("/api/v1/datasets/missing/status")
    assert missing.status_code == 404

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
    model = trained.json()
    assert model["calibration_method"] == "sigmoid"
    assert "brier_score_calibrated" in model["metrics"]["calibration"]
    evaluation = client.post(
        "/api/v1/models/evaluate", json={"model_id": model["model_id"], "split": "test"}
    )
    assert evaluation.status_code == 200
    assert evaluation.json()["classification"]["confusion_matrix_labels"] == ["BENIGN", "MALICIOUS"]
    assert (
        client.post(
            "/api/v1/models/evaluate", json={"model_id": "missing", "split": "test"}
        ).status_code
        == 404
    )

    frame = load_dataset_frame(settings.artifact_dir, "synthetic")
    evidence_id = str(frame.loc[frame["split"] == "test", "evidence_id"].iloc[0])
    created = client.post(
        "/api/v1/alerts", json={"dataset_id": "synthetic", "evidence_id": evidence_id}
    )
    assert created.status_code == 201, created.text
    alert = created.json()
    assert "label" not in alert
    assert "label_binary" not in alert["features"]
    assert client.get(f"/api/v1/alerts/{alert['alert_id']}").status_code == 200
    assert client.get("/api/v1/alerts/missing").status_code == 404

    investigation = client.post(
        "/api/v1/investigations",
        json={
            "alert_id": alert["alert_id"],
            "model_id": model["model_id"],
            "condition": "investigation_bounded_requery",
        },
    )
    assert investigation.status_code == 201, investigation.text
    body = investigation.json()
    assert body["status"] == "COMPLETED"
    assert body["requery_rounds"] <= 2
    assert body["verdict"] in {"BENIGN", "MALICIOUS", "NEEDS_REVIEW"}
    assert body["explanation"]["provider"] == "template"
    assert "label_original" not in investigation.text
    fetched = client.get(f"/api/v1/investigations/{body['investigation_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["verdict"] == body["verdict"]

    experiment = client.post(
        "/api/v1/experiments",
        json={
            "name": "baseline-smoke",
            "dataset_id": "synthetic",
            "model_id": model["model_id"],
            "condition": "ml_baseline",
            "seed": 42,
            "limit": 4,
        },
    )
    assert experiment.status_code == 201, experiment.text
    metrics = experiment.json()["metrics"]
    assert metrics["n_alerts"] == 4
    assert metrics["classification_finalized"]["accuracy"] is not None
    stored = client.get(
        "/api/v1/metrics", params={"experiment_id": experiment.json()["experiment_id"]}
    )
    assert stored.status_code == 200
    assert stored.json()["definitions"]["fidelity_gap"]
    assert client.get("/api/v1/experiments/missing").status_code == 404
    listed_runs = client.get("/api/v1/experiments")
    assert listed_runs.status_code == 200
    assert "ground_truth_label" not in listed_runs.text
    detail = client.get(f"/api/v1/experiments/{experiment.json()['experiment_id']}")
    assert detail.status_code == 200
    assert "ground_truth_label" in detail.text

    bounded_exp = client.post(
        "/api/v1/experiments",
        json={
            "name": "bounded-smoke",
            "dataset_id": "synthetic",
            "model_id": model["model_id"],
            "condition": "investigation_bounded_requery",
            "seed": 42,
            "limit": 4,
        },
    )
    assert bounded_exp.status_code == 201, bounded_exp.text
    compared = client.post(
        "/api/v1/experiments/compare",
        json={
            "baseline_experiment_id": experiment.json()["experiment_id"],
            "candidate_experiment_id": bounded_exp.json()["experiment_id"],
            "n_bootstrap": 200,
            "seed": 42,
        },
    )
    assert compared.status_code == 200, compared.text
    cmp_body = compared.json()
    assert cmp_body["n_paired"] == 4
    assert cmp_body["condition_a"] == "ml_baseline"
    assert cmp_body["condition_b"] == "investigation_bounded_requery"
    assert "mcnemar_strict_accuracy" in cmp_body
    assert "paired_bootstrap" in cmp_body
    assert (
        client.post(
            "/api/v1/experiments/compare",
            json={
                "baseline_experiment_id": experiment.json()["experiment_id"],
                "candidate_experiment_id": "missing",
            },
        ).status_code
        == 404
    )


def test_invalid_input(client, synthetic_csv) -> None:
    del synthetic_csv
    escaped = client.post("/api/v1/datasets/bad/ingest", json={"relative_path": "../secrets.csv"})
    assert escaped.status_code == 400
    labeled = client.post("/api/v1/alerts", json={"features": {"label": 1}})
    assert labeled.status_code == 422
    both = client.post(
        "/api/v1/alerts",
        json={"dataset_id": "synthetic", "evidence_id": "e", "features": {"flow_duration": 1}},
    )
    assert both.status_code == 422
    assert (
        client.post(
            "/api/v1/investigations", json={"alert_id": "missing", "model_id": "missing"}
        ).status_code
        == 404
    )
