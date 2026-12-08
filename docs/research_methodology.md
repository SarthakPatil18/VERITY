# Research methodology

## Question

Can bounded, uncertainty-driven evidence retrieval improve cybersecurity alert investigation, and do its benefits justify the additional complexity, latency, and cost?

VERITY is a measurement system for that question. It is not a claim that the question has already been answered, and it is not a claim that multi-agent investigation is new.

## Outcome of interest

An investigation ends as `BENIGN`, `MALICIOUS`, or `NEEDS_REVIEW`.

The classifier contributes a label and a calibrated probability of that label, when calibration exists. The policy contributes the decision to finalize or to refer. Those are reported separately so a high referral rate cannot be mistaken for high accuracy.

## Comparisons

1. **Conventional baseline.** The logistic regression label is the verdict. There is no retrieval and no `NEEDS_REVIEW` from the policy. This is the score a flow-only model already provides.
2. **Investigation without re-query.** The alert flow is in evidence. Borderline cases that still have unseen related flows are referred, because the policy's context requirement is unmet.
3. **Bounded re-query.** Up to two lookups can satisfy the source-IP gap and the destination-IP gap when those endpoints exist and the store has other flows. If both gaps are retrieved or genuinely unavailable, a borderline case can be finalized as the classifier's label. A missing IP, an empty result, or a record that does not share the endpoint stays `NEEDS_REVIEW`. The score is unchanged. The status rules are in [evidence_sufficiency.md](evidence_sufficiency.md).
4. **Oracle retrieval.** All implemented relationships are fetched once, without labels, and the policy then decides with re-query turned off. This bounds how much related-flow context the store can show. It does not bound accuracy, because the model never sees that context.

## What would count as a benefit

A benefit has to show up in a computed metric: fewer confident mistakes among finalized cases, a referral rate that concentrates on low-confidence alerts, or a cost (rounds, evidence count, latency, failures) that is small relative to that change. A write-up should also say when the conditions produce the same verdicts. That is an informative result for this design, because the score is held fixed on purpose.

## What is controlled

- One prepared frame and one split seed per dataset version.
- One model artifact, with calibration fit on validation only.
- The same thresholds and the same round cap, stored on the experiment.
- Ground truth joined after the controller returns.
- Explanations generated after the verdict commit, and unable to edit it.

## What is not controlled

- CICIDS2017's synthetic attack schedule, label noise, and coarse timestamps.
- Destination port as a service shortcut.
- Source-IP splits moving an entire attack tool into one partition.
- In-split retrieval hiding cross-split destination neighbors.

These are limitations on the claim, not nuisance parameters to be tuned away after seeing the test score.

## Explanation research

The default explanation cites logistic contributions. A fidelity gap on that explanation mostly checks that the perturbation code agrees with a linear model. It is not evidence about a language model. When an HTTP provider is configured, the same metric can be computed for its cited features. The metric's definition and its limits are fixed in `docs/decisions/0005-fidelity-gap.md` before the number is interpreted.

## Reporting rules

The stored fields and the run commands are in [research/experimental-protocol.md](research/experimental-protocol.md).

- Publish the dataset content hash, model version, seed, condition, thresholds, and whether `limit` truncated the split.
- Publish limitations stored on the experiment row.
- Do not fill in a missing cell with a result from another condition or from a paper.
- Do not describe the template provider as a language model.
