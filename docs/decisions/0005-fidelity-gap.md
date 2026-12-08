# 0005 — Fidelity gap

This project defines fidelity gap as:

`FG = CFI - IFI`

IFI is the mean absolute change in calibrated P(MALICIOUS) when each explanation-cited feature is replaced, one at a time, by its training-set median. CFI is the same mean for a control set of the same size. Controls are the non-cited model features with the smallest absolute logistic-regression coefficients. Ties break by feature name, so the control set is deterministic.

`FG < 0` means cited features move the prediction more than controls. `FG > 0` means the opposite. The value is undefined when the model is uncalibrated, when the explanation cites no model feature, when no control feature remains, or when a cited or control feature has no training median.

Setting a trained feature to a supplied value (an addition) is a separate diagnostic. It is not part of FG. A name the model was not trained on is unsupported and does not change the probability.

This is not a published standard under the name "Fidelity Gap." It is the definition used by VERITY so the number can be reproduced. Limits that travel with every result:

- one feature is changed at a time, so interactions are invisible
- the training median can be an unrealistic value
- correlated features can move the score without being cited
- coefficient rank is from the scaled linear model
- a template that cites the largest coefficients will tend to look faithful on this model; that checks the implementation, not a language model

Perturbations are applied in the original feature space and then passed through the saved imputer, scaler, classifier, and calibrator.
