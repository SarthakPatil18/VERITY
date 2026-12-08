"""Classification metrics for the binary BENIGN / MALICIOUS task."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from app.core.constants import BENIGN_LABEL, MALICIOUS_LABEL

LABELS = [BENIGN_LABEL, MALICIOUS_LABEL]


def classification_report(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    matrix = confusion_matrix(y_true, y_pred, labels=LABELS)
    true_negative, false_positive, false_negative, true_positive = matrix.ravel()
    benign_support = int(true_negative + false_positive)
    false_positive_rate = (float(false_positive) / benign_support) if benign_support else None
    per_class = recall_score(y_true, y_pred, labels=LABELS, average=None, zero_division=0)
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_precision": float(
            precision_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)
        ),
        "macro_recall": float(
            recall_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)
        ),
        "macro_f1": float(
            f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)
        ),
        "malicious_precision": float(
            precision_score(
                y_true, y_pred, labels=[MALICIOUS_LABEL], average="macro", zero_division=0
            )
        ),
        "malicious_recall": float(per_class[1]),
        "per_class_recall": {
            BENIGN_LABEL: float(per_class[0]),
            MALICIOUS_LABEL: float(per_class[1]),
        },
        "false_positive_rate": false_positive_rate,
        "support": {
            BENIGN_LABEL: benign_support,
            MALICIOUS_LABEL: int(false_negative + true_positive),
        },
        "confusion_matrix": matrix.astype(int).tolist(),
        "confusion_matrix_labels": LABELS,
    }
