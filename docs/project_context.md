# VERITY — original project brief

This file is the original brief. It is not a description of the code in this repository.

The implemented backend is documented in [README.md](../README.md) and [docs/README.md](README.md). Where this brief mentions XGBoost, a React dashboard, authentication, endpoint or user logs, or a production SOC deployment, those items are not in the code. The baseline is class-weighted logistic regression. There is no frontend and no authentication. SQLite is what has been tested. Do not treat a plan in this file as a result.

---

# 1. Project Identity

- **Project:** VERITY
- **Full form:** Verified, Evidence-based Reasoning & Investigation Triage, Yielding Explanations
- **Project title:** Multi-Agent AI for Security Alert Investigation
- **Project type:** Academic research and software engineering project

## 1.1 What is VERITY?

VERITY is a research-oriented cybersecurity alert investigation system.

It investigates security alerts through a structured pipeline:

1. Evidence retrieval
2. Pattern matching and machine-learning classification
3. Confidence assessment
4. Targeted evidence re-querying when required
5. Reassessment
6. Verdict recording
7. Evidence-backed explanation generation
8. Explanation-faithfulness evaluation

The system investigates whether **bounded, uncertainty-driven evidence retrieval can improve cybersecurity alert investigation compared with conventional machine-learning classification and non-adaptive agent workflows.**

VERITY is not simply an intrusion-detection classifier, an LLM chatbot, or a production SIEM replacement. It is an experimental framework for studying evidence-driven security alert investigation.

---

# 2. Problem Statement

Security Operations Centers (SOCs) receive large volumes of alerts from network monitoring, intrusion detection, endpoint detection, and other security systems.

An alert does not necessarily represent a genuine attack. It may be:
- A genuine malicious event.
- Benign activity incorrectly flagged as suspicious.
- An event that lacks sufficient context to determine its nature.

Traditional machine-learning classifiers generally process available features and return a prediction. However, a static classifier does not inherently investigate what additional information is missing or dynamically request relevant evidence.

Human analysts often need to collect and correlate additional information before making a decision. VERITY explores whether this investigation process can be made more systematic and efficient.

## Central Research Question

**Can bounded, uncertainty-driven evidence retrieval improve cybersecurity alert investigation, and do its benefits justify the additional complexity, latency, and cost?**

## Supporting Research Questions

1. Does targeted evidence retrieval improve classification performance?
2. Does re-querying improve difficult or uncertain cases?
3. Does bounded re-querying offer a better trade-off between decision quality and investigation cost?
4. Are generated explanations faithful to the evidence and model behavior?
5. How does the proposed workflow compare against a conventional ML baseline and a multi-agent workflow without re-querying?

---

# 3. Research Contribution and Positioning

Existing systems, including Google's Agentic SOC, demonstrate that agent-based cybersecurity alert investigation, evidence enrichment, and iterative investigation are already established directions.

Therefore, VERITY must **not** claim that it invented:
- Multi-agent AI for cybersecurity.
- Autonomous security-alert investigation.
- Evidence gathering for security alerts.
- Dynamic investigation in general.
- AI-generated security explanations.

Our research positioning is narrower:

**Controlled experimental evaluation of bounded, uncertainty-driven evidence retrieval, its effect on decision quality, and the faithfulness of the resulting explanations.**

The key technical differentiator is the re-query mechanism, but its value must be experimentally demonstrated. A negative experimental result is acceptable. Never manipulate results to make VERITY appear better.

---

# 4. Core Design Principles

### 4.1 Evidence before conclusions
Every prediction and explanation should be traceable to the available evidence.

### 4.2 Uncertainty triggers investigation
When the assessment does not meet predefined stopping criteria, the system should consider requesting additional evidence.

### 4.3 Re-query must be meaningful
A re-query must retrieve genuinely additional information from an available evidence source. It must not simply repeat the same model call or fabricate missing context.

### 4.4 Bounded investigation
The initial design permits a maximum of **two re-query rounds**. This limit must be configurable, default to two, and be enforced centrally by the investigation controller.

### 4.5 Separation of responsibilities
The ML classifier, confidence/stopping logic, retrieval policy, explanation generator, and evaluation framework must have clearly separated responsibilities.

### 4.6 Explanation is read-only
The explanation component cannot modify the predicted label, model score, calibrated confidence, final verdict, or system actions.

### 4.7 Reproducibility
Every experiment must record its configuration, dataset version, model, parameters, metrics, and execution details.

### 4.8 No fabricated performance claims
Never hardcode or invent accuracy, F1, false-positive reduction, investigation-time reduction, or other performance improvements. Only report results produced by actual experiments.

---

# 5. Overall System Architecture

```text
                SECURITY ALERT
                      |
                      v
              EVIDENCE RETRIEVAL
                      |
                      v
              PATTERN MATCHING
                ML CLASSIFIER
                      |
                      v
           CONFIDENCE ASSESSMENT
                      |
                      v
             STOPPING DECISION
                /         \\
              YES          NO
               |            |
               |            v
               |      RE-QUERY POLICY
               |            |
               |            v
               |     TARGETED RETRIEVAL
               |            |
               |            v
               |       REASSESSMENT
               |            |
               |       MAX 2 ROUNDS
               |            |
               v            v
                 VERDICT RECORD
                       |
                       v
              EXPLANATION AGENT
                  READ-ONLY
                       |
                       v
             FAITHFULNESS TESTING
                       |
                       v
                  FINAL OUTPUT
```

Implement this architecture through modular Python components coordinated by a central investigation controller.

**Do not create unnecessary independent LLM agents.** Not every component needs an LLM. Most components should use deterministic Python logic and conventional ML.

---

# 6. Core Components

## 6.1 Alert Input Layer

Responsibilities:
- Accept an alert or dataset record.
- Validate the input schema.
- Assign or preserve an alert identifier.
- Normalize input into a consistent internal representation.
- Reject malformed or unsupported input.

An alert may contain an alert ID, timestamp, source/destination identifiers, network-flow or event features, dataset identifier, and available metadata. Do not assume every dataset provides every field. The schema must support optional fields.

## 6.2 Evidence Retrieval Component

Responsibilities:
- Retrieve initial evidence associated with an alert.
- Retrieve additional evidence when requested by the re-query policy.
- Return structured evidence records.
- Preserve evidence provenance.

Evidence may include related network flows, relevant event records, historical activity, available host/user context, or related alerts where supported.

Each evidence record should preserve available metadata:
- Evidence ID.
- Source dataset or source system.
- Timestamp.
- Associated alert or entity.
- Evidence type.
- Retrieval round.
- Retrieval action.
- Retrieval reason.

**Dataset constraint:** Selected datasets may not contain all contextual information available in a production SOC. Only implement retrieval actions supported by actual data or explicitly documented simulated data. Never pretend CICIDS2017 contains endpoint logs, user identity records, or arbitrary historical context if it does not.

## 6.3 Pattern-Matching Component

Responsibilities:
- Load a trained ML model.
- Process normalized feature data.
- Produce predictions.
- Return class scores or probabilities where supported.
- Support binary or multiclass classification according to the selected experiment.

Planned technologies: Python, pandas, scikit-learn, and XGBoost.

The initial implementation should establish a strong conventional ML baseline. Model choice should be configurable rather than hardcoded throughout the application.

## 6.4 Confidence and Reasoning Component

Responsibilities:
- Receive model predictions and confidence estimates.
- Apply probability calibration where appropriate.
- Evaluate predefined stopping criteria.
- Decide whether the case can be finalized or requires additional evidence.

Planned calibration methods:
- Platt scaling.
- Isotonic regression.
- Brier score for evaluation.

Do not assume raw classifier scores are calibrated probabilities. The threshold must be configurable and selected using validation data, not tuned against the final test set.

Confidence alone does not guarantee sufficient evidence. Distinguish prediction confidence from evidence sufficiency wherever possible.

Possible outcomes: `FINALIZE`, `REQUERY`, `NEEDS_REVIEW`.

## 6.5 Re-query Policy

This is a central component of VERITY.

Responsibilities:
1. Identify an information gap.
2. Select an allowed retrieval action.
3. Request additional evidence.
4. Ensure the requested evidence is genuinely new.
5. Return the updated evidence set.
6. Allow the controller to reassess the case.

Potential retrieval actions:

| Information gap | Retrieval action |
|---|---|
| Insufficient temporal context | Retrieve a wider time window |
| Related activity unknown | Retrieve correlated events |
| Additional network detail required | Retrieve available related flow records |
| Host/user context missing | Retrieve associated records, only if the dataset supports them |

The initial implementation should use a bounded, transparent, rule-based policy. A learned retrieval policy can be explored later.

Constraints:
- Maximum two re-query rounds by default.
- No infinite loops.
- No repeated identical queries without justification.
- No access outside approved data sources.
- No ground-truth labels exposed to the retrieval policy.
- No fabricated evidence.
- Record every query and its result.

If the retrieval source cannot satisfy a request, return a structured failure or empty result. Do not manufacture evidence.

## 6.6 Investigation Controller / Orchestrator

The central component coordinates the workflow.

Responsibilities:
- Receive the validated alert.
- Invoke evidence retrieval.
- Invoke the classifier.
- Invoke confidence assessment.
- Invoke the re-query policy when required.
- Maintain investigation state.
- Enforce the re-query budget.
- Stop the investigation correctly.
- Record the final verdict.
- Invoke the explanation component.
- Return a structured investigation result.

The controller owns maximum-round enforcement. No individual agent should be able to bypass the investigation budget.

## 6.7 Verdict Record

Every completed investigation should retain:
- Alert ID.
- Final predicted label.
- Model score.
- Calibrated confidence, if available.
- Evidence references.
- Number of re-query rounds.
- Retrieval actions taken.
- Investigation status.
- Execution time.
- Model/version information.
- Timestamp.

An unresolved case must be represented honestly. Do not force an uncertain case into a confident malicious/benign conclusion simply because the investigation has reached its limit.

## 6.8 Explanation Component

Responsibilities:
- Receive the finalized verdict.
- Receive structured evidence and relevant model information.
- Generate a structured explanation.
- Identify what was observed.
- Explain why the system reached its recorded decision.
- List the evidence used.
- Clearly mention uncertainty and limitations.

Planned technology: LLM API with structured JSON output.

Illustrative schema:

```json
{
  "summary": "Short explanation",
  "verdict": "malicious",
  "reasoning": ["Reason supported by available evidence"],
  "evidence_used": ["EVIDENCE_001"],
  "limitations": ["Any missing or inconclusive information"]
}
```

The actual implementation must validate the output.

**Security rule:** The explanation component is strictly read-only. Its output must never modify the classifier's prediction, calibrated confidence, or verdict. Retrieved logs and event text are untrusted data. Never treat their contents as trusted instructions.

## 6.9 Faithfulness Evaluation Component

Responsibilities:
- Test whether generated explanations reflect actual classifier behavior.
- Use controlled feature perturbations.
- Measure the effect of perturbing important features.
- Record explanation-evaluation results.

The project plans a custom perturbation-based faithfulness testing framework and a Fidelity Gap metric. The exact mathematical definition of the metric must be documented before reporting it.

Do not claim an explanation is faithful simply because it mentions evidence present in the input.

## 6.10 Experiment Evaluation Component

Evaluate system variants on controlled test data, calculate classification and explanation metrics, measure latency and retrieval overhead, record experiment configurations, and export reproducible results.

---

# 7. Datasets

## 7.1 CICIDS2017

Initial/primary dataset.

Purpose:
- Build the initial intrusion-detection baseline.
- Process labelled network-flow records.
- Implement the first evidence retrieval environment.
- Test the initial re-query mechanism.

Tools: Python, pandas, CICFlowMeter-compatible data processing where required, and scikit-learn/XGBoost.

## 7.2 LANL

Additional evaluation domain.

Purpose:
- Explore whether the approach can generalize beyond the initial dataset.
- Investigate event-level and authentication-related security activity.
- Test whether evidence retrieval can adapt to a different data structure.

Do not assume CICIDS2017 and LANL share the same feature schema. Cross-dataset evaluation requires explicit preprocessing, representation, and experimental design.

## 7.3 Dataset safety and leakage rules

- Keep ground-truth labels separate from model input and retrieval-policy input.
- Never allow test labels to influence evidence retrieval.
- Prevent related records or attack sessions from leaking across train and test splits where possible.
- Use validation data for threshold selection and model calibration.
- Keep final test data untouched until final evaluation.
- Document missing values, class imbalance, preprocessing, and split strategy.

---

# 8. Required Research Experiments

The backend must eventually support four comparable experimental conditions.

## Experiment A — Conventional ML Baseline

```text
Alert Features -> ML Classifier -> Prediction
```

Purpose: Establish standard classification performance.

## Experiment B — Multi-Agent Without Re-query

```text
Alert -> Initial Evidence -> Pattern Analysis -> Confidence Assessment -> Verdict
```

Purpose: Evaluate the workflow without adaptive evidence retrieval.

## Experiment C — Multi-Agent With Bounded Re-query

```text
Alert -> Initial Evidence -> Assessment
                         |
                  Confidence / Evidence Check
                         |
                  Targeted Retrieval
                         |
                     Reassessment
                         |
                    Final Verdict
```

Purpose: Evaluate the central VERITY hypothesis.

## Experiment D — Oracle Retrieval

Provide predefined additional evidence under a documented experimental protocol to estimate an upper bound on what improved evidence availability could achieve. Oracle evidence must not leak ground-truth labels.

## Required evaluation metrics

**Classification**
- Accuracy
- Precision
- Recall
- Macro-F1
- Per-class recall
- False-positive rate
- Confusion matrix

**Confidence**
- Brier score
- Calibration analysis

**Investigation efficiency**
- Mean investigation latency
- Number of retrieval operations
- Number of re-query rounds
- Evidence retrieved per case
- Retrieval failures
- Cost per investigation where measurable

**Explanation**
- Perturbation-based faithfulness
- Fidelity Gap under its documented definition
- Explanation stability where feasible

Never invent benchmark results.

---

# 9. Planned Technology Stack

| Layer | Planned technology |
|---|---|
| Language | Python |
| Data processing | pandas |
| ML | scikit-learn / XGBoost |
| Calibration | Platt scaling / isotonic regression |
| Calibration evaluation | Brier score |
| Backend API | FastAPI |
| Explanation generation | LLM API with structured JSON |
| Faithfulness | Custom perturbation harness |
| Experiment tracking | MLflow or structured CSV logs |
| Dashboard | React or lightweight HTML — future frontend phase |

Do not introduce additional infrastructure without a clear requirement.

Avoid premature adoption of Kubernetes, microservices, distributed agent frameworks, vector databases, Kafka, Redis/Celery, complex cloud deployment, or multiple LLM providers. These are not necessary for the first backend implementation.

Use the simplest maintainable architecture that satisfies the research requirements.

---

# 10. Backend API Expectations

The backend should expose clear, versioned API routes.

Proposed route structure:

```text
/api/v1/health

/api/v1/datasets
/api/v1/datasets/{dataset_id}/status
/api/v1/datasets/{dataset_id}/ingest

/api/v1/models
/api/v1/models/train
/api/v1/models/evaluate

/api/v1/alerts
/api/v1/alerts/{alert_id}

/api/v1/investigations
/api/v1/investigations/{investigation_id}

/api/v1/experiments
/api/v1/experiments/{experiment_id}

/api/v1/metrics
```

These are proposed endpoints, not a requirement to implement every route immediately.

Keep routes thin. Put application logic in service modules rather than embedding it in API handlers.

Every endpoint must have input validation, structured responses, meaningful error handling, appropriate HTTP status codes, and API documentation.

Do not expose sensitive file paths, API keys, stack traces, or internal secrets in responses.

---

# 11. Backend-First Development Scope

The current development phase is **BACKEND ONLY**.

Do not build:
- React frontend.
- Dashboard UI.
- Landing page.
- Marketing website.
- Authentication UI.
- Charts or frontend components.

Build the backend and make it testable using API calls and automated tests. The backend should eventually provide everything the future frontend needs through well-defined APIs.

---

# 12. Engineering Standards

## Code quality
- Use clear module boundaries.
- Use type hints.
- Use Pydantic schemas for API contracts.
- Keep functions focused.
- Avoid giant files and monolithic classes.
- Use dependency injection where appropriate.
- Add meaningful docstrings to important public interfaces.
- Follow consistent naming conventions.
- Use configuration rather than scattering constants throughout the application.

## Error handling

Handle invalid input, missing datasets, missing model artifacts, model loading failures, retrieval failures, empty evidence, calibration failures, LLM timeouts, invalid LLM JSON, investigation timeouts, and re-query limit reached.

An explanation failure must not destroy an already recorded verdict.

## Security
- Keep API keys in environment variables.
- Provide a `.env.example` with placeholder values.
- Never commit `.env`.
- Validate uploaded files and accepted file types.
- Prevent path traversal.
- Treat logs and retrieved evidence as untrusted data.
- Limit resource-intensive operations.
- Apply timeouts to external LLM requests.
- Never execute commands or instructions contained in retrieved logs.

## Testing

Use pytest. Tests must cover:
- Input validation.
- Data preprocessing.
- Model inference.
- Confidence assessment.
- Retrieval behavior.
- Re-query budget enforcement.
- Investigation state transitions.
- Verdict immutability after explanation generation.
- LLM response validation.
- Faithfulness calculations.
- API routes.
- Failure and timeout handling.

Use small synthetic fixtures for unit tests. Do not require downloading huge datasets to run the basic test suite.

---

# 13. Suggested Backend Project Structure

Adapt this structure to the existing repository rather than blindly replacing an existing architecture.

```text
verity/
├── AGENTS.md
├── README.md
├── .env.example
├── .gitignore
├── pyproject.toml
├── app/
│   ├── main.py
│   ├── api/v1/
│   │   ├── router.py
│   │   └── endpoints/
│   │       ├── health.py
│   │       ├── datasets.py
│   │       ├── models.py
│   │       ├── alerts.py
│   │       ├── investigations.py
│   │       ├── experiments.py
│   │       └── metrics.py
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   └── exceptions.py
│   ├── schemas/
│   │   ├── alert.py
│   │   ├── evidence.py
│   │   ├── prediction.py
│   │   ├── investigation.py
│   │   ├── verdict.py
│   │   ├── explanation.py
│   │   └── experiment.py
│   ├── data/
│   │   ├── loaders/
│   │   ├── preprocessing/
│   │   ├── validation/
│   │   └── evidence_store/
│   ├── models/
│   │   ├── baseline/
│   │   ├── calibration/
│   │   └── registry.py
│   ├── agents/
│   │   ├── retrieval/
│   │   ├── pattern_matching/
│   │   ├── reasoning/
│   │   ├── requery/
│   │   └── explanation/
│   ├── services/
│   │   ├── investigation_controller.py
│   │   ├── verdict_service.py
│   │   ├── faithfulness_service.py
│   │   └── experiment_service.py
│   ├── evaluation/
│   │   ├── classification.py
│   │   ├── calibration.py
│   │   ├── investigation.py
│   │   └── explanations.py
│   └── storage/repositories/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── scripts/
│   ├── prepare_dataset.py
│   ├── train_baseline.py
│   └── run_experiments.py
├── artifacts/
│   ├── models/
│   └── experiment_results/
└── docs/
    ├── architecture.md
    ├── research_methodology.md
    ├── api.md
    └── decisions.md
```

This is a suggested structure. Inspect the actual repository and adapt it.

---

# 14. Current Development Priorities

Implement in this order.

### Phase 1 — Foundation
- Inspect repository.
- Establish backend project structure.
- Configure FastAPI.
- Add settings and environment management.
- Add health endpoint.
- Define core Pydantic schemas.
- Add tests and developer instructions.

### Phase 2 — Dataset Pipeline
- Implement CICIDS2017 loader.
- Implement preprocessing.
- Define feature schema.
- Validate data.
- Create leakage-resistant train/validation/test splits.
- Document the evidence relationships supported by the dataset.

### Phase 3 — Conventional ML Baseline
- Train initial classifier.
- Save model artifact.
- Implement prediction service.
- Implement probability calibration.
- Implement baseline evaluation.

### Phase 4 — Investigation Workflow
- Implement evidence store.
- Implement initial evidence retrieval.
- Implement re-query actions.
- Implement confidence/stopping policy.
- Implement central controller.
- Enforce maximum two re-query rounds.
- Record evidence provenance and investigation history.

### Phase 5 — Explanation and Evaluation
- Integrate an LLM API through a provider abstraction.
- Add structured explanation generation.
- Enforce read-only explanation behavior.
- Implement perturbation-based faithfulness evaluation.
- Add latency, query-count, and cost measurements.

### Phase 6 — Experiments and API Completion
- Implement four experimental conditions.
- Compare their results.
- Save reproducible experiment records.
- Complete API endpoints.
- Add integration tests.
- Document how to run the complete backend.

LANL integration and additional retrieval strategies should follow only after the CICIDS2017 workflow is working reliably.

---

# 15. Explicitly Out of Scope for the Initial Version

Do not expand the project into:
- Autonomous incident response.
- Automatic firewall blocking.
- Automatic endpoint isolation.
- Malware execution or sandbox analysis.
- Phishing detection.
- Full SIEM replacement.
- Production SOC integrations.
- Autonomous remediation.
- A large enterprise agent ecosystem.
- Blockchain-based security.
- Unnecessary RAG infrastructure.
- Multi-cloud deployment.

These can be considered future directions only if the core research system is completed.

---

# 16. Rules for Every Coding Agent

1. Read this file before starting work.
2. Inspect the repository before modifying anything.
3. Do not assume an implementation exists because it appears in this document.
4. Do not overwrite existing working code without understanding it.
5. Do not introduce dependencies without explaining why they are needed.
6. Do not invent dataset fields or evidence sources.
7. Do not use ground-truth labels as model or retrieval-policy inputs.
8. Do not allow the explanation component to change a verdict.
9. Do not bypass the re-query budget.
10. Do not fabricate evaluation results.
11. Write tests for every important feature.
12. Update documentation when architecture or behavior changes.
13. Keep the implementation reproducible.
14. Prefer a small working implementation over a large unfinished architecture.
15. If a requirement is ambiguous, document the ambiguity and ask before making a major architectural decision.

---

# 17. Definition of Done

A backend feature is not complete merely because the code runs.

It is complete when:
- The implementation meets its stated responsibility.
- Input and output contracts are documented.
- Error handling is implemented.
- Relevant tests pass.
- No secrets are committed.
- No unsupported behavior is claimed.
- Documentation is updated.
- The implementation is reproducible.

**The ultimate objective is a working, testable, research-oriented cybersecurity investigation backend—not just an impressive-looking architecture.**

---

*End of VERITY project instructions.*
