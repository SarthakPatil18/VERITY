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
    if y_true.shape[0] == 0 or y_pred.shape[0] == 0:
        raise ValueError("Classification metrics require at least one case.")
    if y_true.shape[0] != y_pred.shape[0]:
        raise ValueError("Classification labels and predictions have different lengths.")
    matrix = confusion_matrix(y_true, y_pred, labels=LABELS)
    true_negative, false_positive, false_negative, true_positive = matrix.ravel()
    benign_support = int(true_negative + false_positive)
    malicious_support = int(false_negative + true_positive)
    false_positive_rate = (float(false_positive) / benign_support) if benign_support else None
    false_negative_rate = (float(false_negative) / malicious_support) if malicious_support else None
    precision = precision_score(y_true, y_pred, labels=LABELS, average=None, zero_division=0)
    recall = recall_score(y_true, y_pred, labels=LABELS, average=None, zero_division=0)
    f1 = f1_score(y_true, y_pred, labels=LABELS, average=None, zero_division=0)
    supports = {"BENIGN": benign_support, "MALICIOUS": malicious_support}
    per_class = {
        label: {
            "precision": float(precision[index]),
            "recall": float(recall[index]),
            "f1": float(f1[index]),
            "support": supports[label],
        }
        for index, label in enumerate(LABELS)
    }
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
        "malicious_precision": float(per_class[MALICIOUS_LABEL]["precision"]),
        "malicious_recall": float(per_class[MALICIOUS_LABEL]["recall"]),
        "per_class_precision": {label: per_class[label]["precision"] for label in LABELS},
        "per_class_recall": {label: per_class[label]["recall"] for label in LABELS},
        "per_class_f1": {label: per_class[label]["f1"] for label in LABELS},
        "per_class": per_class,
        "false_positive_rate": false_positive_rate,
        "false_negative_rate": false_negative_rate,
        "support": {
            BENIGN_LABEL: benign_support,
            MALICIOUS_LABEL: malicious_support,
        },
        "confusion_matrix": matrix.astype(int).tolist(),
        "confusion_matrix_labels": LABELS,
    }
