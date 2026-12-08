# 0004 — Platt scaling by default

The base model is logistic regression, which already emits probabilities, but those probabilities are not automatically well calibrated under class weighting. A second logistic regression maps validation-set decision scores to probabilities (Platt scaling, API value `sigmoid`). Isotonic regression is available on the same validation scores. It is not the default. The implementation refuses it below 20 validation rows or 5 rows of each class, because a smaller split is enough for the algorithm to memorize a step and not enough to treat that step as a stable map. Meeting the floor does not mean the isotonic fit is more accurate than Platt scaling. Synthetic checks do not decide that.

`predict_proba` from the base model is stored as `raw_scores` and as `brier_score_uncalibrated`. `calibrated_confidence` is filled only from the calibrator. The investigation policy reads the calibrated value. The baseline condition still emits a class from the calibrated 0.5 threshold when a calibrator exists, and reports `is_calibrated`.

Test rows are not used to fit either stage. There is no search over `C` or the penalty, so the test report is not a selection score.
