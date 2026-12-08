"""Dataset, model, investigation, and experiment on the synthetic flow export."""

from __future__ import annotations

from app.agents.explanation.generator import ExplanationGenerator
from app.agents.retrieval.retriever import DatasetEvidenceRetriever
from app.core.exceptions import ExplanationError
from app.data.evidence_store.store import EvidenceStore
from app.integrations.llm.template import TemplateExplanationProvider
from app.schemas.alert import AlertContext
from app.schemas.experiment import ExperimentCreateRequest
from app.schemas.prediction import PredictionResult
from app.services.alert_service import AlertService
from app.services.dataset_cache import DatasetCache
from app.services.dataset_service import DatasetService
from app.services.experiment_service import ExperimentService
from app.services.investigation_service import InvestigationService
from app.services.model_service import ModelService
from app.storage.database import session_scope
from tests.fixtures.synthetic import requery_topology, write_synthetic_cicids


def test_train_predict_and_experiment(settings, tmp_path) -> None:
    csv_path = write_synthetic_cicids(tmp_path / "sample.csv")
    from app.data.pipeline import prepare_cicids2017

    prepared = prepare_cicids2017(
        csv_path,
        seed=42,
        train_fraction=settings.train_fraction,
        validation_fraction=settings.validation_fraction,
        max_bytes=settings.max_dataset_bytes,
    )
    with session_scope(settings) as session:
        dataset = DatasetService(session, settings).register_prepared(
            prepared, name="CICIDS2017", source="synthetic", version="test"
        )
        model = ModelService(session, settings, DatasetCache()).train(
            dataset_id=dataset.dataset_id, name="logistic_baseline", seed=42, calibration="sigmoid"
        )
        report = ModelService(session, settings, DatasetCache()).evaluate(model.model_id, "test")
        assert report.classification["support"]
        assert 0.0 <= report.calibration["brier_score_calibrated"] <= 1.0
        assert report.warning is None
        cache = DatasetCache()
        investigations = InvestigationService(
            session,
            settings,
            cache,
            ExplanationGenerator(TemplateExplanationProvider()),
        )
        experiment = ExperimentService(session, settings, cache, investigations).run(
            ExperimentCreateRequest(
                name="bounded",
                dataset_id=dataset.dataset_id,
                model_id=model.model_id,
                condition="investigation_bounded_requery",
                seed=42,
                limit=6,
            )
        )
    assert experiment.status == "COMPLETED"
    assert experiment.metrics["n_alerts"] == 6
    assert experiment.metrics["faithfulness"]["mean_fidelity_gap"] is not None
    assert experiment.metrics["investigation"]["mean_requery_rounds"] <= 2
    assert experiment.limitations
    assert "template" in " ".join(experiment.limitations)


def test_real_store_two_rounds_do_not_expose_labels(settings) -> None:
    from app.agents.pattern_matching.matcher import PatternMatcher
    from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
    from app.services.investigation_controller import ControllerRequest, InvestigationController

    class Repo:
        def start(self, *args, **kwargs):
            return None

        def save_verdict(self, record):
            self.record = record

        def save_explanation(self, *args, **kwargs):
            return None

        def save_explanation_error(self, *args, **kwargs):
            return None

        def mark_completed(self, *args, **kwargs):
            return None

    class Borderline:
        def predict(self, features):
            return PredictionResult(
                model_name="logistic_baseline",
                model_version="1",
                predicted_label="MALICIOUS",
                raw_scores={"BENIGN": 0.3, "MALICIOUS": 0.7},
                calibrated_confidence=0.7,
                calibrated_probabilities={"BENIGN": 0.3, "MALICIOUS": 0.7},
                is_calibrated=True,
                feature_contributions={"total_fwd_packets": 1.0},
            )

    frame = requery_topology()
    store = EvidenceStore(frame, ["flow_duration", "total_fwd_packets"], dataset_id="d", split=None)
    controller = InvestigationController(
        matcher=PatternMatcher(Borderline()),
        retriever=DatasetEvidenceRetriever(store),
        policy=RequeryPolicy(PolicyConfig()),
        explainer=ExplanationGenerator(TemplateExplanationProvider()),
        repository=Repo(),
        policy_config=PolicyConfig(),
    )
    record = controller.run(
        ControllerRequest(
            alert=AlertContext(
                alert_id="a1",
                dataset_id="d",
                evidence_id="alert",
                features={"flow_duration": 10.0, "total_fwd_packets": 1000.0},
                source_ip="10.0.0.8",
                destination_ip="10.0.0.1",
                split="test",
            ),
            condition="investigation_bounded_requery",
            model_id="m",
            model_name="logistic_baseline",
            model_version="1",
            dataset_version="v",
            max_requery_rounds=2,
            generate_explanation=True,
            allowed_features=("flow_duration", "total_fwd_packets"),
        )
    )
    assert record.requery_rounds == 2
    assert {item.evidence_id for item in record.evidence} == {"alert", "source-peer", "dest-peer"}
    for item in record.evidence:
        dumped = item.model_dump()
        assert "label_binary" not in dumped
        assert "label_original" not in dumped
    assert record.verdict == "MALICIOUS"


def _borderline_controller(store: EvidenceStore):
    from app.agents.pattern_matching.matcher import PatternMatcher
    from app.agents.reasoning.policy import PolicyConfig, RequeryPolicy
    from app.services.investigation_controller import InvestigationController

    class Repo:
        def start(self, *args, **kwargs):
            return None

        def save_verdict(self, record):
            return None

        def save_explanation(self, *args, **kwargs):
            return None

        def save_explanation_error(self, *args, **kwargs):
            return None

        def mark_completed(self, *args, **kwargs):
            return None

    class Borderline:
        def predict(self, features):
            return PredictionResult(
                model_name="logistic_baseline",
                model_version="1",
                predicted_label="MALICIOUS",
                raw_scores={"BENIGN": 0.3, "MALICIOUS": 0.7},
                calibrated_confidence=0.7,
                calibrated_probabilities={"BENIGN": 0.3, "MALICIOUS": 0.7},
                is_calibrated=True,
                feature_contributions={"total_fwd_packets": 1.0},
            )

    return InvestigationController(
        matcher=PatternMatcher(Borderline()),
        retriever=DatasetEvidenceRetriever(store),
        policy=RequeryPolicy(PolicyConfig()),
        explainer=ExplanationGenerator(TemplateExplanationProvider()),
        repository=Repo(),
        policy_config=PolicyConfig(),
    )


def test_single_flow_with_ips_has_no_related_flows(settings) -> None:
    from app.services.investigation_controller import ControllerRequest

    frame = requery_topology().iloc[[0]].reset_index(drop=True)
    store = EvidenceStore(frame, ["flow_duration", "total_fwd_packets"], dataset_id="d")
    record = _borderline_controller(store).run(
        ControllerRequest(
            alert=AlertContext(
                alert_id="a1",
                dataset_id="d",
                evidence_id="alert",
                features={"flow_duration": 10.0, "total_fwd_packets": 1000.0},
                source_ip="10.0.0.8",
                destination_ip="10.0.0.1",
                split="test",
            ),
            condition="investigation_bounded_requery",
            model_id="m",
            model_name="logistic_baseline",
            model_version="1",
            dataset_version="v",
            max_requery_rounds=2,
            generate_explanation=False,
            allowed_features=("flow_duration", "total_fwd_packets"),
        )
    )
    assert record.requery_rounds == 0
    assert record.decision_reason == "borderline_context_resolved"
    assert record.evidence_ids == ["alert"]


def test_store_without_ips_is_missing_endpoint_not_resolved(settings) -> None:
    import pandas as pd

    from app.services.investigation_controller import ControllerRequest

    frame = requery_topology().iloc[[0]].copy()
    frame["source_ip"] = pd.NA
    frame["destination_ip"] = pd.NA
    store = EvidenceStore(frame, ["flow_duration", "total_fwd_packets"], dataset_id="d")
    record = _borderline_controller(store).run(
        ControllerRequest(
            alert=AlertContext(
                alert_id="a1",
                dataset_id="d",
                evidence_id="alert",
                features={"flow_duration": 10.0, "total_fwd_packets": 1000.0},
                split="test",
            ),
            condition="investigation_bounded_requery",
            model_id="m",
            model_name="logistic_baseline",
            model_version="1",
            dataset_version="v",
            max_requery_rounds=9,
            generate_explanation=False,
            allowed_features=("flow_duration", "total_fwd_packets"),
        )
    )
    assert record.requery_rounds == 0
    assert record.decision_reason == "missing_endpoint"
    assert record.verdict == "NEEDS_REVIEW"


def test_oracle_neighborhood_keeps_provenance_and_no_labels(settings) -> None:
    from app.services.investigation_controller import ControllerRequest

    store = EvidenceStore(
        requery_topology(), ["flow_duration", "total_fwd_packets"], dataset_id="d"
    )
    record = _borderline_controller(store).run(
        ControllerRequest(
            alert=AlertContext(
                alert_id="a1",
                dataset_id="d",
                evidence_id="alert",
                features={"flow_duration": 10.0, "total_fwd_packets": 1000.0},
                source_ip="10.0.0.8",
                destination_ip="10.0.0.1",
                split="test",
            ),
            condition="oracle_retrieval",
            model_id="m",
            model_name="logistic_baseline",
            model_version="1",
            dataset_version="v",
            max_requery_rounds=2,
            generate_explanation=False,
            allowed_features=("flow_duration", "total_fwd_packets"),
        )
    )
    assert record.requery_rounds == 0
    assert record.decision_reason == "borderline_context_resolved"
    assert {item.evidence_id for item in record.evidence} == {"alert", "source-peer", "dest-peer"}
    for item in record.evidence:
        dumped = item.model_dump()
        assert "label_binary" not in dumped
        assert "label_original" not in dumped
        assert item.source_file == "synthetic.csv"
        assert item.retrieval_reason


def test_explanation_failure_leaves_the_sql_verdict(settings, tmp_path) -> None:
    csv_path = write_synthetic_cicids(tmp_path / "sample.csv")
    from app.data.pipeline import prepare_cicids2017

    prepared = prepare_cicids2017(
        csv_path,
        seed=42,
        train_fraction=settings.train_fraction,
        validation_fraction=settings.validation_fraction,
        max_bytes=settings.max_dataset_bytes,
    )

    class Boom:
        name = "boom"

        def generate(self, packet):
            raise ExplanationError("provider down")

    with session_scope(settings) as session:
        dataset = DatasetService(session, settings).register_prepared(
            prepared, name="CICIDS2017", source="synthetic", version="test"
        )
        model = ModelService(session, settings, DatasetCache()).train(
            dataset_id=dataset.dataset_id, name="logistic_baseline", seed=42, calibration="sigmoid"
        )
        frame = prepared.frame
        evidence_id = str(frame.loc[frame["split"] == "test", "evidence_id"].iloc[0])
        alert = AlertService(session, settings, DatasetCache()).create_from_dataset(
            dataset.dataset_id, evidence_id
        )
        record = InvestigationService(
            session, settings, DatasetCache(), ExplanationGenerator(Boom())
        ).run(
            alert_id=alert.alert_id,
            model_id=model.model_id,
            condition="ml_baseline",
            generate_explanation=True,
        )
        stored = InvestigationService(
            session, settings, DatasetCache(), ExplanationGenerator(TemplateExplanationProvider())
        ).get(record.investigation_id)
    assert stored.verdict in {"BENIGN", "MALICIOUS"}
    assert stored.explanation is None
    assert stored.explanation_error == "provider down"
    assert stored.predicted_label == stored.verdict
