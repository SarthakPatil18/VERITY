# CICIDS2017 statistical analysis

Checked 9 December 2026. Status: **not performed**.

The four-condition record is [cicids2017-four-condition-results.md](cicids2017-four-condition-results.md). Every condition is `not_run`. There are no paired test cases, so no difference was estimated.

No confidence interval, p-value, or effect size is reported. A test was not applied to an empty sample. A missing comparison is not a null result and is not a significant result.

## What would have been compared

The protocol compares the four conditions only when they share `cohort_sha256`, the dataset version, the model version, the artifact hash, the thresholds, the retrieval caps, and the temporal window. Those identifiers do not exist for this dataset.

The quantities in the request, and why no test was chosen:

| Question | Test used | Why |
| --- | --- | --- |
| Classification metrics | None | No finalized verdicts |
| Investigation outcomes | None | No investigation rows |
| NEEDS_REVIEW rates | None | No included cases. The rate is defined in the experiment metrics and was not computed |
| Evidence volume | None | No retrieval events |
| Latency | None | No durations. Mean and median are the stored summaries. P95 is not implemented, so it was not invented |
| Faithfulness and Fidelity Gap | None | No perturbation sample. `FG = CFI - IFI` remains the definition in ADR 0005 |
| Operational trade-off | None | There is no pair of quality and cost to compare |

## Assumptions that are not met

A paired comparison needs the same alert in each condition. That pairing does not exist.

A bootstrap interval needs the observed cases. Resampling an empty set would not be a confidence interval.

Alerts that share a source IP are not independent. The project methodology already says not to treat point estimates as a significance result, and not to add a test that ignores that. A future comparison, once the rows exist, should stay paired on alert id and should state the source-IP dependence. That design was not run.

Multiple-comparison correction does not apply when zero tests were run.

## Interpretation

There is no numerical difference to call an improvement. The oracle was not run, so it is not an accuracy bound. `NEEDS_REVIEW` was not observed, so it was not treated as correct or incorrect.

## Reproducibility

No experiment id, seed consumption, runtime version, or artifact hash belongs to a CICIDS2017 run. The underlying experiment output was not edited, because there is no output.

The underlying files that would feed a later analysis are the exported experiment rows. They were not created.
