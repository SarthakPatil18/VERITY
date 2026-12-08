# 0002 — Retrieval does not change the classifier score

The baseline is trained on one flow. Neighbor features are not in that model. Scoring neighbors, or aggregating them into the alert vector, would be a second model and a second leakage review.

The investigation therefore keeps the score fixed and lets retrieval affect only sufficiency for borderline confidence. Experiments must be written that way. A null difference in predicted labels across conditions is the expected consequence of this decision, not a bug.
