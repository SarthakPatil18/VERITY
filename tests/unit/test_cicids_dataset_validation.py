"""Read-only CICIDS validation. These fixtures are not the published dataset."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.data.validation.cicids_report import (
    render_cicids_validation_markdown,
    validate_cicids2017,
)

_HEADER = (
    "Flow ID, Source IP, Source Port, Destination IP, Destination Port, Protocol, "
    "Timestamp, Flow Duration, Label"
)


def _row(flow: str, source: str, label: str, duration: str = "10") -> str:
    return f"{flow},{source},40000,10.2.0.1,80,6,03/07/2017 09:00:00,{duration},{label}"


def test_missing_directory_is_blocked_and_does_not_invent_counts(tmp_path: Path) -> None:
    report = validate_cicids2017(tmp_path / "cicids2017", data_dir=tmp_path)
    encoded = json.dumps(report)
    assert report["status"] == "blocked"
    assert report["dataset_valid"] is False
    assert report["csv_parsing_succeeded"] is False
    assert report["pipeline_compatible"] is False
    assert report["model_trained"] is False
    assert report["files_modified"] is False
    assert report["checks"]["class_distribution"]["status"] == "not_run"
    assert "BENIGN" not in report["checks"]["class_distribution"]
    assert "successful CSV parse is not dataset validity" in report["validity_statement"]
    text = render_cicids_validation_markdown(report)
    assert "were not started" in text
    assert "Not measured" in text
    json.loads(encoded)


def test_validation_does_not_modify_a_defective_csv(tmp_path: Path) -> None:
    path = tmp_path / "day.csv"
    body = "\n".join(
        [
            "Flow ID, Source IP, Source Port, Destination IP, Destination Port, Protocol, "
            "Timestamp, Flow Duration, Flow Bytes/s, Label, Fwd Header Length, Fwd Header Length.1",
            "a,10.0.0.1,1,10.2.0.1,80,6,03/07/2017 09:00:00,10,1,BENIGN,1,1",
            "a,10.0.0.1,1,10.2.0.1,80,6,03/07/2017 09:00:00,10,1,BENIGN,1,1",
            "b,10.0.0.2,1,10.2.0.2,80,6,03/07/2017 09:01:00,10,inf,BENIGN,1,1",
            "c,10.0.0.3,1,10.2.0.3,80,6,03/07/2017 09:02:00,10,1,  ,1,1",
            "d,10.0.0.4,1,10.2.0.4,80,6,03/07/2017 09:03:00,abc,1,DoS Hulk,1,1",
            "e,10.0.0.5,1,10.2.0.5,80,6,03/07/2017 09:04:00,10,1,Mystery Attack,1,1",
            "1,2,3",
        ]
    )
    path.write_text(body + "\n", encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    report = validate_cicids2017(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    codes = {item["code"] for item in report["problems"]}
    assert "infinite_values" in codes
    assert "blank_labels" in codes
    assert "non_numeric_values" in codes
    assert "unrecognized_labels" in codes
    assert "corrupt_rows" in codes
    assert "duplicate_records" in codes
    assert "known_duplicate_column" in codes
    counts = report["checks"]["benign_and_malicious_counts"]
    assert counts["blank_excluded"] == 1
    assert counts["MALICIOUS"] == 2
    assert report["dataset_valid"] is False
    assert report["csv_parsing_succeeded"] is True
    assert "Parsing success is not validity" in report["checks"]["files"]["summary"]


def test_session_aware_shape_is_pipeline_compatible_but_not_a_published_archive(
    tmp_path: Path,
) -> None:
    rows = [_HEADER]
    for index in range(3):
        rows.append(_row(f"b{index}", f"10.1.0.{index + 1}", "BENIGN", "50"))
        rows.append(_row(f"m{index}", f"10.8.0.{index + 1}", "DoS Hulk", "5"))
    path = tmp_path / "sample.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    report = validate_cicids2017(path, seed=42)
    assert report["csv_parsing_succeeded"] is True
    assert report["pipeline_compatible"] is True
    assert report["retrieval_experiment_compatible"] is True
    assert report["checks"]["potential_data_leakage"]["split_strategy"] == "source_ip_group"
    assert report["dataset_valid"] is False
    assert report["provenance_confirmed"] is False
    assert report["model_trained"] is False
    codes = {item["code"] for item in report["problems"]}
    assert "published_file_set_incomplete" in codes
    assert "provenance_unconfirmed" in codes
