"""Paired statistical comparison between two exported VERITY experiment runs."""

from __future__ import annotations

import numpy as np
from scipy.stats import binomtest

from app.core.constants import BENIGN_LABEL, MALICIOUS_LABEL, NEEDS_REVIEW_LABEL

FINALIZED_VERDICTS = {BENIGN_LABEL, MALICIOUS_LABEL}

COMPARISON_LIMITATIONS = (
    "Alerts sharing a source_ip are not independent. Case-level McNemar p-values and "
    "bootstrap confidence intervals treat alerts as exchangeable and should not be "
    "interpreted as independent-host significance tests.",
)


def _validate_pair_compatibility(exp_a: dict, exp_b: dict) -> None:
    cfg_a = exp_a.get("config") or {}
    cfg_b = exp_b.get("config") or {}
    for key in (
        "cohort_sha256",
        "dataset_version",
        "model_version",
        "artifact_sha256",
        "calibration_method",
    ):
        val_a = cfg_a.get(key)
        val_b = cfg_b.get(key)
        if not val_a or not val_b or val_a != val_b:
            raise ValueError(
                f"Experiments cannot be paired: mismatched or missing '{key}' ({val_a!r} vs {val_b!r})."
            )


def _extract_paired_cases(exp_a: dict, exp_b: dict) -> list[tuple[dict, dict]]:
    cases_a = {
        c["evidence_id"]: c
        for c in (exp_a.get("metrics") or {}).get("cases", [])
        if c.get("included", True)
    }
    cases_b = {
        c["evidence_id"]: c
        for c in (exp_b.get("metrics") or {}).get("cases", [])
        if c.get("included", True)
    }
    if set(cases_a.keys()) != set(cases_b.keys()) or not cases_a:
        raise ValueError("Experiments must have the same non-empty set of included evidence_ids.")
    return [(cases_a[eid], cases_b[eid]) for eid in sorted(cases_a.keys())]


def _mcnemar_exact(correct_a: np.ndarray, correct_b: np.ndarray) -> dict:
    n = int(correct_a.size)
    if n == 0:
        return {
            "n_pairs": 0,
            "n_a_only": 0,
            "n_b_only": 0,
            "accuracy_a": None,
            "accuracy_b": None,
            "accuracy_diff": None,
            "p_value": None,
        }
    a_only = int(np.sum(correct_a & ~correct_b))
    b_only = int(np.sum(~correct_a & correct_b))
    discordant = a_only + b_only
    p_value = float(binomtest(b_only, discordant, 0.5).pvalue) if discordant > 0 else 1.0
    acc_a = float(np.mean(correct_a))
    acc_b = float(np.mean(correct_b))
    return {
        "n_pairs": n,
        "n_a_only": a_only,
        "n_b_only": b_only,
        "accuracy_a": acc_a,
        "accuracy_b": acc_b,
        "accuracy_diff": acc_b - acc_a,
        "p_value": p_value,
    }


def _paired_bootstrap_ci(
    values_a: np.ndarray,
    values_b: np.ndarray,
    *,
    n_bootstrap: int,
    rng: np.random.Generator,
) -> dict:
    diff = values_b.astype(float) - values_a.astype(float)
    n = diff.size
    mean_diff = float(np.mean(diff))
    if n == 0 or n_bootstrap <= 0:
        return {"mean_diff": None, "ci_low": None, "ci_high": None}
    indices = rng.integers(0, n, size=(n_bootstrap, n))
    boot_means = diff[indices].mean(axis=1)
    ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])
    return {
        "mean_diff": mean_diff,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
    }


def compare_experiments(
    exp_a: dict,
    exp_b: dict,
    *,
    n_bootstrap: int = 1000,
    seed: int = 42,
) -> dict:
    """Compare two compatible experiment exports on their paired cohort."""
    _validate_pair_compatibility(exp_a, exp_b)
    pairs = _extract_paired_cases(exp_a, exp_b)

    strict_a = np.array([a["verdict"] == a["ground_truth_label"] for a, _ in pairs], dtype=bool)
    strict_b = np.array([b["verdict"] == b["ground_truth_label"] for _, b in pairs], dtype=bool)

    both_finalized = [
        (a, b)
        for a, b in pairs
        if a["verdict"] in FINALIZED_VERDICTS and b["verdict"] in FINALIZED_VERDICTS
    ]
    fin_a = np.array(
        [a["verdict"] == a["ground_truth_label"] for a, _ in both_finalized], dtype=bool
    )
    fin_b = np.array(
        [b["verdict"] == b["ground_truth_label"] for _, b in both_finalized], dtype=bool
    )

    review_a = np.array([a["verdict"] == NEEDS_REVIEW_LABEL for a, _ in pairs], dtype=float)
    review_b = np.array([b["verdict"] == NEEDS_REVIEW_LABEL for _, b in pairs], dtype=float)
    lat_a = np.array([float(a.get("duration_ms") or 0.0) for a, _ in pairs], dtype=float)
    lat_b = np.array([float(b.get("duration_ms") or 0.0) for _, b in pairs], dtype=float)

    rng = np.random.default_rng(seed)
    return {
        "condition_a": exp_a.get("condition"),
        "condition_b": exp_b.get("condition"),
        "cohort_sha256": (exp_a.get("config") or {}).get("cohort_sha256"),
        "n_paired": len(pairs),
        "n_bootstrap": n_bootstrap,
        "seed": seed,
        "mcnemar_strict_accuracy": _mcnemar_exact(strict_a, strict_b),
        "mcnemar_both_finalized_accuracy": _mcnemar_exact(fin_a, fin_b),
        "paired_bootstrap": {
            "strict_accuracy_diff": _paired_bootstrap_ci(
                strict_a.astype(float), strict_b.astype(float), n_bootstrap=n_bootstrap, rng=rng
            ),
            "needs_review_rate_diff": _paired_bootstrap_ci(
                review_a, review_b, n_bootstrap=n_bootstrap, rng=rng
            ),
            "mean_latency_ms_diff": _paired_bootstrap_ci(
                lat_a, lat_b, n_bootstrap=n_bootstrap, rng=rng
            ),
        },
        "limitations": list(COMPARISON_LIMITATIONS),
    }
