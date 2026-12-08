"""Small CICIDS2017-shaped CSV used by tests. It is not the real dataset."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def write_synthetic_cicids(
    path: Path, *, n_per_class: int = 10, flows_per_host: int = 4, seed: int = 42
) -> Path:
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    for class_index, label, packets, duration in (
        (0, "BENIGN", 2, 50_000),
        (1, "DoS Hulk", 10_000, 10),
    ):
        for host in range(n_per_class):
            source = f"10.1.{class_index}.{host + 1}"
            for flow_index in range(flows_per_host):
                rows.append(
                    {
                        "Flow ID": f"{source}-flow-{flow_index}",
                        " Source IP": source,
                        " Source Port": 40_000 + flow_index,
                        " Destination IP": f"10.2.0.{(flow_index % 5) + 1}",
                        " Destination Port": 80 if flow_index % 2 == 0 else 443,
                        " Protocol": 6,
                        " Timestamp": f"03/07/2017 09:{flow_index:02d}:00",
                        " Flow Duration": duration + int(rng.integers(0, 20)),
                        " Total Fwd Packets": packets + int(rng.integers(0, 5)),
                        " Total Backward Packets": 1 + int(rng.integers(0, 3)),
                        "Flow Bytes/s": 1000.0,
                        " Idle Mean": float(rng.normal(0, 1)),
                        " Label": label,
                    }
                )
    duplicate = dict(rows[0])
    rows.append(duplicate)
    rows[3]["Flow Bytes/s"] = np.inf
    rows[4][" Total Fwd Packets"] = ""
    rows.append(
        {
            **rows[1],
            "Flow ID": "missing-ip",
            " Source IP": "",
            " Label": "BENIGN",
            " Total Fwd Packets": 3,
            " Flow Duration": 40_000,
            "Flow Bytes/s": 10,
        }
    )
    rows.append({**rows[2], "Flow ID": "blank-label", " Label": "  "})
    rows.append(
        {
            **rows[5],
            "Flow ID": "web",
            " Source IP": "10.9.0.9",
            " Label": "Web Attack \u2013 Brute Force",
            " Total Fwd Packets": 9000,
            " Flow Duration": 12,
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def requery_topology() -> pd.DataFrame:
    """Three flows whose source and destination relationships are disjoint."""

    def row(evidence_id: str, source: str, destination: str, row_number: int, label: str) -> dict:
        return {
            "evidence_id": evidence_id,
            "source_file": "synthetic.csv",
            "source_row": row_number,
            "split": "test",
            "timestamp_parsed": pd.Timestamp("2017-07-03 09:00:00")
            + pd.Timedelta(minutes=row_number),
            "timestamp_raw": "03/07/2017 09:00:00",
            "source_ip": source,
            "destination_ip": destination,
            "source_port": 1000 + row_number,
            "destination_port": 80,
            "protocol": 6,
            "flow_duration": 10.0 if label == "MALICIOUS" else 50_000.0,
            "total_fwd_packets": 1000.0 if label == "MALICIOUS" else 2.0,
            "label_binary": label,
            "label_original": "DoS Hulk" if label == "MALICIOUS" else "BENIGN",
        }

    return pd.DataFrame(
        [
            row("alert", "10.0.0.8", "10.0.0.1", 0, "MALICIOUS"),
            row("source-peer", "10.0.0.8", "10.0.0.99", 1, "MALICIOUS"),
            row("dest-peer", "10.0.0.50", "10.0.0.1", 2, "BENIGN"),
        ]
    )
