"""The investigation path must not read ground-truth labels."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas.evidence import EvidenceRecord

ROOT = Path(__file__).resolve().parents[2]
INVESTIGATION_MODULES = (
    "app/agents/reasoning/policy.py",
    "app/agents/reasoning/sufficiency.py",
    "app/agents/requery/policy.py",
    "app/agents/retrieval/retriever.py",
    "app/services/investigation_controller.py",
)
FORBIDDEN = {"label_for", "label_original", "label_binary", "ground_truth_label"}


def test_investigation_modules_do_not_read_labels() -> None:
    for relative in INVESTIGATION_MODULES:
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            name = None
            if isinstance(node, ast.Attribute):
                name = node.attr
            elif isinstance(node, ast.Name):
                name = node.id
            assert name not in FORBIDDEN, f"{relative} references {name}"


def test_evidence_record_rejects_a_label_field() -> None:
    payload = {
        "evidence_id": "e",
        "source_file": "synthetic.csv",
        "source_row": 0,
        "retrieval_round": 0,
        "retrieval_action": "initial",
        "retrieval_reason": "alert",
        "relationship": "alert_flow",
        "features": {"flow_duration": 1.0},
        "label_original": "BENIGN",
    }
    with pytest.raises(ValidationError):
        EvidenceRecord.model_validate(payload)
