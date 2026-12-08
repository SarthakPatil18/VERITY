# Explanations

An explanation is written after the verdict row is committed. It cannot replace the verdict, the predicted label, the raw scores, the calibrated confidence, or the evidence list. `restore_verdict` puts those fields back if a later step changes the in-memory record, and the evidence ids are restored the same way. A provider failure stores `explanation_error` and leaves the committed verdict in place.

The explanation object has no verdict field. Extra keys returned by a provider, including a verdict, are ignored. Feature names that are not in the trained model, and evidence ids that were not retrieved, are dropped and the drop is recorded in `limitations`.

## Template provider

`VERITY_LLM_PROVIDER=template` is the default. It does not call a network. It ranks `feature_contributions` by absolute value and cites the names that are also in `allowed_features`. The same packet produces the same text. If the model supplied no contributions, the explanation says so and cites nothing. The summary names the recorded verdict (`BENIGN`, `MALICIOUS`, or `NEEDS_REVIEW`). That wording does not change the verdict.

## Optional HTTP provider

`openai_compatible` needs `VERITY_LLM_BASE_URL`, `VERITY_LLM_API_KEY`, and `VERITY_LLM_MODEL`. A missing or blank key fails before a request. The key is sent as an `Authorization` header. A retry logs the attempt number and, for HTTP failures, the status code. The investigation then logs one `explanation_failed` or `explanation_generated` line. Those lines do not record the key, the request headers, the response body, or the retrieved flow text. `sk-` tokens and `Authorization: Bearer` values are also stripped by the logging filter.

`VERITY_LLM_TIMEOUT_SECONDS` must be positive. `VERITY_LLM_MAX_RETRIES` is 0, 1, or 2 (default 1), so the provider makes at most three attempts. Timeouts and status 429, 500, 502, 503, and 504 are retried up to that limit. Other HTTP statuses, transport errors, invalid JSON, and a body that is not the explanation object are not retried.

## Untrusted evidence

Retrieved flows are data. The user message keeps the finished case outside `<untrusted_evidence>` and puts only sanitized evidence fields inside it. Sanitization removes characters below ASCII 32 other than newline and tab, and replaces a forged `</untrusted_evidence>` so a field cannot close the block. The system instruction tells the model not to follow instructions in that block. The application does not execute evidence text.

## Fidelity gap

The project definition, also in [ADR 0005](decisions/0005-fidelity-gap.md), is not a published standard:

`FG = CFI - IFI`

IFI is the mean absolute change in calibrated P(MALICIOUS) when each cited model feature is replaced, one at a time, by its training median. CFI is the same mean for an equal-sized control set: non-cited features with the smallest absolute logistic coefficients, ties broken by name.

The gap is undefined when the model is uncalibrated, the explanation cites no model feature, no control feature remains, or a cited or control feature has no training median.

Two other perturbations are diagnostics. They do not change the formula.

- Removal is the median replacement above.
- Addition sets one trained feature to a supplied finite value. A name the model was not trained on is unsupported, and the predictor ignores it, so the probability does not change.
- An irrelevant feature is a control (small coefficient) or a name outside the model. A small-coefficient control should move P(MALICIOUS) less than a cited discriminative feature on this linear model. That checks the implementation. It is not a research claim that an explanation is faithful.

A negative gap on the template provider is expected when the template cites the largest coefficients of a linear model. Report a gap only when `defined` is true and the formula and limitations travel with the number. Do not describe the template, or an unmeasured run, as faithful.
