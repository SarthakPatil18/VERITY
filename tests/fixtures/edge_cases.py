"""Synthetic CSV faults for the ingestion tests.

These files are shaped like a CICFlowMeter export. They are not CICIDS2017,
and a metric computed from them is not a research result.
"""

from __future__ import annotations

from pathlib import Path


def write_faulty_flow_csv(path: Path) -> Path:
    """Duplicate headers, a CWR spelling, an unexpected column, and bad rows."""
    header = (
        "Destination Port,Flow Duration,Flow Duration,CWR Flag Count,CWE Flag Count,"
        "Protocol,Source IP,Label,Operator Note"
    )
    lines = [header]
    for index in range(4):
        lines.append(f"80,10,99,0,1,6,10.0.0.{index},BENIGN,note")
        lines.append(f"443,1000,5,1,0,6,10.1.0.{index},DoS Hulk,note")
    lines.append("80,11,99,0,1,6,10.0.0.1,BENIGN\u00a0,note")
    lines.append("80,abc,99,0,1,6,10.0.0.50,BENIGN,note")
    lines.append("443,inf,5,1,0,6,10.1.0.50,DoS Hulk,note")
    lines.append("80,12,99,0,1,6,10.0.0.2,   ,note")
    lines.append(",,,,,,,,")
    lines.append("80,10,99,0,1,6,10.8.0.1,BENIGN,note,EXTRA")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_header_only_csv(path: Path) -> Path:
    path.write_text("Destination Port,Flow Duration,Label\n", encoding="utf-8")
    return path


def write_empty_csv(path: Path) -> Path:
    path.write_bytes(b"")
    return path
