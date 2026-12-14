"""Efficiency metrics for an investigation condition. Computed from run records."""

from __future__ import annotations

import numpy as np


def efficiency_report(rows: list[dict]) -> dict:
    if not rows:
        return {
            "mean_latency_ms": None,
            "median_latency_ms": None,
            "p95_latency_ms": None,
            "mean_requery_rounds": None,
            "mean_evidence_count": None,
            "evidence_volume": None,
            "mean_retrieval_operations": None,
            "retrieval_operations": None,
            "retrieval_failure_rate": None,
            "llm_calls": 0,
            "llm_failures": 0,
            "llm_total_tokens": None,
            "llm_cost": None,
            "mean_retrieval_latency_ms": None,
            "retrieval_latency_ms": None,
            "mean_explanation_latency_ms": None,
            "explanation_latency_ms": None,
        }
    latency = np.array([float(row["duration_ms"]) for row in rows], dtype=float)
    rounds = np.array([int(row["requery_rounds"]) for row in rows], dtype=float)
    evidence = np.array([int(row["evidence_count"]) for row in rows], dtype=float)
    operations = np.array([int(row["retrieval_operations"]) for row in rows], dtype=float)
    failures = np.array([int(row["retrieval_failures"]) for row in rows], dtype=float)
    tokens = [row["llm_tokens"] for row in rows if row.get("llm_tokens") is not None]
    if any("retrieval_latency_ms" in row for row in rows):
        retrieval_latency = np.array(
            [float(row.get("retrieval_latency_ms") or 0.0) for row in rows], dtype=float
        )
        mean_retrieval_latency = float(retrieval_latency.mean())
        total_retrieval_latency = float(retrieval_latency.sum())
    else:
        mean_retrieval_latency = None
        total_retrieval_latency = None
    if any("explanation_latency_ms" in row for row in rows):
        explanation_latency = np.array(
            [float(row.get("explanation_latency_ms") or 0.0) for row in rows], dtype=float
        )
        mean_explanation_latency = float(explanation_latency.mean())
        total_explanation_latency = float(explanation_latency.sum())
    else:
        mean_explanation_latency = None
        total_explanation_latency = None
    return {
        "mean_latency_ms": float(latency.mean()),
        "median_latency_ms": float(np.median(latency)),
        "p95_latency_ms": float(np.percentile(latency, 95)),
        "mean_requery_rounds": float(rounds.mean()),
        "mean_evidence_count": float(evidence.mean()),
        "evidence_volume": int(evidence.sum()),
        "mean_retrieval_operations": float(operations.mean()),
        "retrieval_operations": int(operations.sum()),
        "retrieval_failure_rate": float((failures > 0).mean()),
        "llm_calls": int(
            sum(1 for row in rows if row.get("llm_provider") not in {None, "template"})
        ),
        "llm_failures": int(sum(1 for row in rows if row.get("explanation_error"))),
        "llm_total_tokens": int(sum(tokens)) if tokens else None,
        "llm_cost": None,
        "mean_retrieval_latency_ms": mean_retrieval_latency,
        "retrieval_latency_ms": total_retrieval_latency,
        "mean_explanation_latency_ms": mean_explanation_latency,
        "explanation_latency_ms": total_explanation_latency,
    }
