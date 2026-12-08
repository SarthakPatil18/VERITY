"""Choose the alerts for an experiment without reading labels.

The same dataset version, split, seed, and limit produce the same ordered
cohort for every condition. The order is a shuffle of the sorted evidence ids,
so it does not depend on the row order of the frame.
"""

from __future__ import annotations

import hashlib
import json

import numpy as np


def select_cohort(evidence_ids: list[str], *, seed: int, limit: int | None) -> list[str]:
    cohort = sorted({str(item) for item in evidence_ids if str(item)})
    rng = np.random.default_rng(seed)
    rng.shuffle(cohort)
    if limit is not None:
        return cohort[:limit]
    return cohort


def cohort_digest(evidence_ids: list[str]) -> str:
    payload = "\n".join(evidence_ids).encode()
    return hashlib.sha256(payload).hexdigest()


def run_fingerprint(parts: dict) -> str:
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()
