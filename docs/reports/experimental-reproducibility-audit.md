# Experimental reproducibility audit

Reviewed 8 December 2026, 10:04 pm IST. This is a read of the protocol and the code. No experiment was run for this review. No CICIDS2017 result is reported. No implementation file was changed.

The four conditions are still `ml_baseline`, `investigation_no_requery`, `investigation_bounded_requery`, and `oracle_retrieval`. The classifier still scores only the alert flow. `oracle_retrieval` is still described as a bound on retrieved context, not on accuracy. Fidelity gap is still `FG = CFI - IFI` in `app/evaluation/faithfulness.py` and `docs/decisions/0005-fidelity-gap.md`.

## What was read

- `AGENTS.md`
- `docs/research_methodology.md`
- `docs/research/experimental-protocol.md` and `docs/experiment_protocol.md`
- `docs/decisions/0005-fidelity-gap.md`
- `app/services/experiment_service.py`, `scripts/run_experiments.py`, `app/schemas/experiment.py`
- `app/evaluation/cohort.py`, `app/evaluation/metrics.py`, `app/evaluation/investigation.py`, `app/evaluation/faithfulness.py`
- `app/services/investigation_controller.py` (condition branches)
- `app/agents/retrieval/retriever.py`, `app/data/evidence_store/store.py`
- `app/data/preprocessing/split.py`, `app/models/baseline/train.py`, `app/models/calibration/calibrator.py`
- `tests/evaluation/test_experiment_framework.py`

## Audit

| # | Check | Status | What the code does |
| --- | --- | --- | --- |
| 1 | Same eligible cases | Recorded, not enforced as one launch | `select_cohort` sorts evidence ids in the requested split, shuffles with the experiment seed, then applies `limit`. The condition is not an input. `scripts/run_experiments.py` uses one seed, split, and limit for every condition when `--condition` is omitted. Nothing in `ExperimentService.run` checks that the other three rows exist or that their `cohort_sha256` values match. |
| 2 | Same dataset split | Recorded | The split is the `split` column already stored on the frame. Conditions do not redraw it. The stored config keeps the strategy, `split_algorithm_version`, split seed, fractions, and counts. |
| 3 | Ground-truth leakage | Held at the controller boundary | `public_record` copies provenance and features, not `label_binary` or `label_original`. The retriever does not call `label_for`. `ExperimentService` reads `GroundTruthRepository` only after `InvestigationController.run` returns. Split assignment does use the group label to stratify source-IP groups. That is disclosed in `app/data/preprocessing/split.py` and is not model input. |
| 4 | Reproducible seeds | Recorded for the three seeds that exist | Experiment seed, split seed, and model seed are stored. Cohort shuffle and group split use `numpy.random.default_rng`. Logistic regression uses `random_state=seed`. Platt scaling uses the same seed. The experiment row does not store the NumPy or scikit-learn version. A later NumPy Generator change can reshuffle a cohort even when the seed integer is unchanged. |
| 5 | Model version | Recorded | `model_id`, `model_version`, algorithm, calibration method, and `artifact_sha256` are on the experiment config. |
| 6 | Configuration | Partial | The fingerprint covers dataset id, version, content hash, model id and version, condition, experiment seed, split name, limit, faithfulness sample size, whether explanations run, the two confidence thresholds, the re-query cap, the provider name, and `cohort_sha256`. It does not cover `max_evidence_per_action`, `oracle_max_evidence`, or `temporal_window_seconds`. Those change retrieval and are not part of the repeat check. |
| 7 | Evidence provenance | On the investigation, not on the case line | Each retrieved record keeps evidence id, source file, source row, round, action, reason, and relationship. The experiment case stores `evidence_ids` and `investigation_id`. Source file, source row, and relationship stay on the investigation row. An export of the case list alone does not contain them. |
| 8 | Retrieval counts | Recorded | Each included case stores `retrieval_operations`, `retrieval_failures`, and `evidence_count`. The aggregate stores the sum, the mean, and the failure rate. |
| 9 | Re-query reasons | Partial | `requery_reasons` is the `retrieval_reason` on each `REQUERYING` history event, which is the policy reason for that round. The initial retrieval reason and the oracle relationship reason are on the evidence records, not in `requery_reasons`. `decision_reason` is stored separately and is the stopping reason, not the list of retrieval reasons. |
| 10 | Latency | One clock, not a retrieval clock | `duration_ms` is the investigation wall clock through explanation. Mean and median of that value are stored. Per-retrieval `latency_ms` is on the investigation history and is not aggregated. Wall-clock time will differ across repeats on the same machine. |
| 11 | Investigation outcome | Recorded | Included cases store verdict, decision reason, predicted label, calibrated confidence, raw and calibrated P(MALICIOUS), and `is_calibrated`. |
| 12 | Explanation metrics | Recorded as point means | At most `faithfulness_sample_size` cases, in cohort order, that have cited features. The stored summary is the mean fidelity gap, mean influential-feature impact, mean control-feature impact, attempt counts, and explanation-failure count. Per-case deltas are on the case. There is no interval around the mean. |
| 13 | Failures and exclusions | Recorded | A `VerityError` on one alert appends `included: false` and a reason, and that alert is outside the classification denominator. A missing ground-truth row is excluded the same way. An unexpected exception marks the experiment `FAILED`, clears `run_fingerprint`, and keeps the cases collected so far. |
| 14 | Artifact preservation | The database row is the record | A completed row is not updated by a later run. The same fingerprint is refused. `--allow-repeat` inserts another row and leaves the first. There is no separate immutable bundle of the frame, the joblib file, and the metrics. The config stores hashes. Replacing the file on disk does not rewrite the row, and the row does not keep a copy of the file. |
| 15 | Repeated-run consistency | Refused, not remeasured | The fingerprint blocks a second completed row with the same recorded configuration. The repository test `test_four_conditions_share_a_cohort_and_a_repeat_does_not_overwrite` checks that on a synthetic fixture with `limit=4`. This review did not re-run it and did not run the published dataset. Classification and fidelity can match on a repeat because the model and the template explanation are deterministic. Mean latency will not match, because it is wall-clock time. |

## Comparisons are not statistical estimates

No module computes a confidence interval, a bootstrap, a standard error, or a significance test. A search of the tree found no `scipy.stats`, bootstrap, or p-value. `experiment_metrics` returns point estimates. Two conditions can be set side by side only by joining stored rows. The protocol says to do that when `cohort_sha256`, dataset version, and model version match. It does not also require the thresholds, the evidence cap, or the temporal window to match, although the thresholds are stored and the caps are not in the fingerprint.

These point estimates answer different questions, and mixing them would not be a test of retrieval:

- `classification_finalized` uses only verdicts that are `BENIGN` or `MALICIOUS`. The finalized set is a different subset in each condition, because the policy is what changes. Accuracy on that subset is not the accuracy of the same alerts.
- `strict_accuracy` uses every included case and counts `NEEDS_REVIEW` as incorrect. It mixes referral with classification error.
- Calibration is computed for included cases that have both scores, including `NEEDS_REVIEW`. The score is the alert flow in every condition. On the same included alerts, the Brier score is a property of the model, not of retrieval.
- The fidelity sample is the first cases in cohort order whose explanation cites a model feature, up to the sample size. If one condition fails an explanation, the next case fills the slot. The sets can differ. For the template provider the cited features come from the alert-flow coefficients, so the gap mostly repeats the linear model. ADR 0005 already says that. It is not a language-model result.

Alerts that share a source IP are not independent. The split keeps a source IP in one partition, and that source can contribute many test alerts. An interval that treated alerts as independent draws would be too narrow. The case line does not store `source_ip`. Clustering would have to join the investigation evidence.

### What a later comparison would have to assume

This review does not add a test. If one is added later, the assumption has to be written next to it.

A paired comparison is the comparison this design can support. The same `evidence_id` is in each condition's `cohort_evidence_ids` when the cohort digest matches. The informative paired outcomes are whether the verdict changed and whether the wall-clock cost changed. McNemar's test, if used for verdict changes, assumes that each alert is one independent pair and that only discordant pairs carry information. Source-IP dependence breaks the independence assumption, so a significant McNemar result would overstate the evidence. A permutation or bootstrap that resamples source-IP groups, not alerts, matches the split. That procedure assumes the groups in the test split are the units that could have been assigned elsewhere, and that the group list is large enough for the interval to mean something. CICIDS2017 concentrates attack tools on few source IPs, which the split limitation already states. A handful of groups does not support a tight interval even with a cluster bootstrap.

A confidence interval around a mean fidelity gap would describe the alerts that happened to fall in the fidelity sample. It would not describe a language model when the provider is `template`. It would also assume the sample was drawn the way the interval says. The current sample is a prefix of the shuffled cohort, not a fresh draw inside the experiment.

Four conditions and the metric list in the protocol are many comparisons. No correction is applied because no test is run. Running one test per metric and per pair without a predeclared primary comparison would make a lone small p-value expected even if retrieval changed nothing. The methodology already names the outcome that would count as a benefit: fewer confident mistakes among finalized cases, referral concentrated on low-confidence alerts, or a cost that is small relative to that change. Those are the comparisons worth defining before any test.

## What this review did not do

- It did not run `scripts/run_experiments.py` on CICIDS2017 or on the synthetic fixture.
- It did not change training, calibration, retrieval, the controller, or the metrics.
- It did not treat a matching cohort digest as a measured improvement.
- It did not treat the absence of a statistical test as a failed experiment. The tests were never part of this design.

Approval is required before any of the gaps above are implemented.
