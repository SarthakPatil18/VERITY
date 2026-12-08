# 0004 — Platt scaling by default

The base model is logistic regression, which already emits probabilities, but those probabilities are not automatically well calibrated under class weighting. A second logistic regression maps validation-set decision scores to probabilities (Platt scaling, API value `sigmoid`). Isotonic regression is available when the validation split is large enough to support it; it is not the default because small validation splits overfit a step function.

`predict_proba` from the base model is stored as `raw_scores` and as `brier_score_uncalibrated`. `calibrated_confidence` is filled only from the calibrator. The investigation policy reads the calibrated value. The baseline condition still emits a class from the calibrated 0.5 threshold when a calibrator exists, and reports `is_calibrated`.

Test rows are not used to fit either stage. There is no search over `C` or the penalty, so the test report is not a selection score.
