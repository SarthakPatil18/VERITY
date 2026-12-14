# Backend modules

One process. HTTP handlers validate and delegate. The investigation policy is not in the route functions.

| Path | Responsibility |
| --- | --- |
| `app/main.py` | Application factory, startup, shutdown, CORS when configured |
| `app/api/` | `/api/v1` routes, error shape, request-size and cross-site checks |
| `app/core/` | Settings, structured logs, path checks, error types, shared constants |
| `app/schemas/` | Pydantic contracts at the process boundary |
| `app/data/loaders/` | CICFlowMeter CSV read, including duplicate headers and bad rows |
| `app/data/preprocessing/` | Cleaning and the train, validation, and test split |
| `app/data/pipeline.py` | The prepared frame shared by training and retrieval |
| `app/data/evidence_store/` | Indexes for IP and time relationships. Labels stay off the public record |
| `app/models/baseline/` | Class-weighted logistic regression |
| `app/models/calibration/` | Platt scaling or isotonic regression on validation scores |
| `app/models/prediction/` | Score one alert flow. Unknown keys are ignored. Missing required features are an error |
| `app/models/artifacts/` | Joblib load and save, confined to the artifact directory |
| `app/agents/retrieval/` | Retrieval adapter. It does not read `label_for` |
| `app/agents/pattern_matching/` | The classifier call on the alert flow |
| `app/agents/reasoning/` | Sufficiency and the stopping policy |
| `app/agents/requery/` | Next permitted action when a gap is still open |
| `app/agents/explanation/` | Drops feature names and evidence ids the provider was not allowed to cite |
| `app/services/investigation_controller.py` | State machine, round cap, verdict commit, then explanation |
| `app/services/experiment_service.py` | Cohort, four conditions, and the ground-truth join after the controller returns |
| `app/evaluation/` | Classification, calibration, investigation cost, fidelity gap, and paired statistical comparison |
| `app/storage/` | SQLAlchemy models, sessions, repositories |
| `app/integrations/llm/` | Template provider and the optional HTTP provider |
| `scripts/` | Inspect, train, evaluate, run/export/compare experiments, validate CICIDS2017, and `scripts/ci.sh` |
| `alembic/` | Revisions `0001_initial` and `0002_experiment_fingerprint` |
| `tests/` | Synthetic fixtures. They do not need the published CSVs |

A repository method commits its own change. An explanation failure after the verdict commit does not remove the verdict.
