"""Read-only CICIDS2017 checks.

The report counts defects. It does not rewrite a CSV, drop a row on disk,
change a label, or train a model. A successful parse is recorded separately
from dataset validity.
"""

from __future__ import annotations

import csv
import hashlib
import math
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from app.core.constants import (
    ABSOLUTE_MAX_DATASET_BYTES,
    ABSOLUTE_MAX_DATASET_ROWS,
    DROPPED_DUPLICATE_COLUMNS,
    IDENTIFIER_COLUMNS,
    KNOWN_NUMERIC_FEATURES,
)
from app.core.exceptions import DatasetValidationError
from app.core.timeutil import utcnow
from app.data.columns import (
    dedupe_column_names,
    file_sha256,
    normalize_column_name,
    normalize_label,
    parse_timestamp,
)
from app.data.loaders.cicids2017 import discover_csv_files
from app.data.preprocessing.split import assign_dataset_splits

# Usual TrafficLabelling / GeneratedLabelledFlows member names.
# Wednesday uses a lowercase "w". Thursday uses the publisher spelling "Infilteration".
PUBLISHED_FLOW_FILES = (
    "Monday-WorkingHours.pcap_ISCX.csv",
    "Tuesday-WorkingHours.pcap_ISCX.csv",
    "Wednesday-workingHours.pcap_ISCX.csv",
    "Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv",
    "Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv",
    "Friday-WorkingHours-Morning.pcap_ISCX.csv",
    "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv",
    "Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv",
)

_UNUSABLE_IP = {"", "nan", "<na>", "none"}
_EXAMPLE_LIMIT = 20
_LABEL_LIMIT = 200
_UNIQUE_IP_CAP = 500_000
_CHECK_NAMES = (
    "files",
    "schemas",
    "required_columns",
    "duplicate_headers",
    "missing_and_invalid_values",
    "class_distribution",
    "benign_and_malicious_counts",
    "duplicate_records",
    "ip_availability",
    "potential_data_leakage",
    "pipeline_compatibility",
)
_CHECK_TITLES = {
    "files": "Files",
    "schemas": "Schemas",
    "required_columns": "Required columns",
    "duplicate_headers": "Duplicate headers",
    "missing_and_invalid_values": "Missing and invalid values",
    "class_distribution": "Class distribution",
    "benign_and_malicious_counts": "BENIGN and MALICIOUS counts",
    "duplicate_records": "Duplicate records",
    "ip_availability": "IP availability",
    "potential_data_leakage": "Potential data leakage",
    "pipeline_compatibility": "Pipeline compatibility",
}


def validate_cicids2017(
    path: Path,
    *,
    data_dir: Path | None = None,
    seed: int = 42,
    train_fraction: float = 0.70,
    validation_fraction: float = 0.15,
    checked_at: datetime | None = None,
) -> dict:
    """Inspect `path` without writing into it."""
    moment = checked_at or utcnow()
    resolved = path.expanduser()
    try:
        resolved = resolved.resolve()
    except OSError:
        resolved = path
    problems: list[dict] = []
    files, discover_error = _discover(path)
    report: dict = {
        "dataset": "CICIDS2017",
        "checked_at": moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "path": str(path),
        "resolved_path": str(resolved),
        "files_modified": False,
        "records_dropped_on_disk": 0,
        "labels_rewritten_on_disk": False,
        "model_trained": False,
        "stopped": True,
        "csv_parsing_succeeded": False,
        "pipeline_compatible": False,
        "retrieval_experiment_compatible": False,
        "provenance_confirmed": False,
        "dataset_valid": False,
        "research_ready": False,
        "validity_statement": (
            "A successful CSV parse is not dataset validity. "
            "This repository has no UNB checksum list, so a filename match would not "
            "prove that the bytes are the published archive."
        ),
        "data_directory": _list_dir(data_dir) if data_dir is not None else None,
        "published_flow_files": [{"name": name, "found": False} for name in PUBLISHED_FLOW_FILES],
        "files": [],
        "problems": problems,
    }
    if discover_error:
        problems.append(discover_error)
        report["status"] = "blocked"
        report["stop_reason"] = discover_error["message"]
        report["checks"] = {name: _not_run(discover_error["message"]) for name in _CHECK_NAMES}
        report["measured"] = False
        return report

    file_reports: list[dict] = []
    schemas: list[dict] = []
    totals = _new_totals()
    completed_any = False
    for item in files:
        scanned = _scan_file(item, totals)
        file_reports.append(scanned["summary"])
        if scanned["schema"] is not None:
            schemas.append(scanned["schema"])
        problems.extend(scanned["problems"])
        completed_any = completed_any or scanned["summary"]["completed"]
    report["files"] = file_reports
    report["csv_parsing_succeeded"] = completed_any
    _mark_published(report, file_reports, problems)
    _compare_schemas(schemas, problems)
    leakage = _leakage(files, schemas, totals, seed, train_fraction, validation_fraction)
    problems.extend(leakage["problems"])
    compatible, retrieval = _compatibility(file_reports, totals, leakage, problems)
    report["pipeline_compatible"] = compatible
    report["retrieval_experiment_compatible"] = retrieval
    report["dataset_valid"] = False
    report["checks"] = _checks(file_reports, schemas, totals, leakage, compatible, retrieval)
    report["measured"] = True
    report["status"] = "checked"
    blocking = [item for item in problems if item["severity"] == "blocking"]
    if blocking:
        report["stop_reason"] = (
            f"{len(blocking)} blocking problem(s), starting with {blocking[0]['code']}. "
            "No model was trained."
        )
    else:
        report["stop_reason"] = (
            "Validation finished and stopped. No model was trained. "
            "dataset_valid stays false because provenance is not confirmed "
            "or because warning-level defects were found."
        )
    if any(item["severity"] in {"blocking", "warning"} for item in problems):
        report["dataset_valid"] = False
    return report


def render_cicids_validation_markdown(report: dict) -> str:
    """Render the machine-readable report as the human validation note."""
    lines = [
        "# CICIDS2017 dataset validation",
        "",
        f"Checked {report['checked_at']}. Path `{report['path']}`.",
        "",
        "This check is read-only. Original files were not modified, no record was dropped "
        "from a file, no label was rewritten on disk, and no model was trained.",
        "",
        report["validity_statement"],
        "",
        "## Verdict",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| status | {report['status']} |",
        f"| csv_parsing_succeeded | {str(report['csv_parsing_succeeded']).lower()} |",
        f"| pipeline_compatible | {str(report['pipeline_compatible']).lower()} |",
        f"| retrieval_experiment_compatible | {str(report['retrieval_experiment_compatible']).lower()} |",
        f"| provenance_confirmed | {str(report['provenance_confirmed']).lower()} |",
        f"| dataset_valid | {str(report['dataset_valid']).lower()} |",
        f"| research_ready | {str(report['research_ready']).lower()} |",
        f"| stopped | {str(report['stopped']).lower()} |",
        "",
        report["stop_reason"],
        "",
        "## Problems",
        "",
    ]
    problems = report["problems"]
    if not problems:
        lines.append("No problems were recorded.")
    else:
        lines.extend(
            [
                "| Severity | Code | Message |",
                "| --- | --- | --- |",
            ]
        )
        for item in problems:
            message = str(item["message"]).replace("|", "/")
            lines.append(f"| {item['severity']} | `{item['code']}` | {message} |")
    lines.extend(["", "## Files", ""])
    if report["data_directory"] is not None:
        listing = report["data_directory"]
        if listing["exists"]:
            names = ", ".join(entry["name"] for entry in listing["entries"])
            if names:
                lines.append(f"Data directory `{listing['path']}` contains: {names}.")
            else:
                lines.append(
                    f"Data directory `{listing['path']}` has no dataset files. "
                    "Hidden entries such as `.gitkeep` are not listed."
                )
        else:
            lines.append(f"Data directory `{listing['path']}` does not exist.")
        lines.append("")
    found = [item["name"] for item in report["published_flow_files"] if item["found"]]
    missing = [item["name"] for item in report["published_flow_files"] if not item["found"]]
    lines.append(
        "Published GeneratedLabelledFlows names found: "
        + (", ".join(found) if found else "none")
        + "."
    )
    lines.append("Not found: " + ", ".join(missing) + ".")
    lines.append("")
    if not report["files"]:
        lines.append("No CSV file was opened.")
    else:
        lines.extend(
            [
                "| File | Bytes | SHA-256 | Completed | Rows parsed | Corrupt rows |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for item in report["files"]:
            lines.append(
                f"| {item['name']} | {item['bytes']} | `{item['sha256']}` | "
                f"{str(item['completed']).lower()} | {item['parsed_rows']} | {item['corrupt_rows']} |"
            )
    lines.extend(["", "## Checks", ""])
    for name in _CHECK_NAMES:
        check = report["checks"][name]
        lines.append(f"### {_CHECK_TITLES[name]}")
        lines.append("")
        if check["status"] == "not_run":
            lines.append(f"Not measured. {check['reason']}")
        else:
            lines.append(check["summary"])
        lines.append("")
    lines.extend(
        [
            "## Stop",
            "",
            "Validation stopped here. Training, the four experimental conditions, "
            "and a statistical comparison were not started from this check.",
            "",
            "Reproduce this report with:",
            "",
            "```bash",
            "python scripts/validate_cicids2017.py --csv data/cicids2017",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def _discover(path: Path) -> tuple[list[Path], dict | None]:
    try:
        return discover_csv_files(path), None
    except DatasetValidationError as exc:
        return [], _problem("blocking", "no_csv_files", exc.message)


def _list_dir(path: Path) -> dict:
    if not path.exists():
        return {"path": str(path), "exists": False, "entries": []}
    entries = []
    for item in sorted(path.iterdir(), key=lambda entry: entry.name):
        if item.name.startswith("."):
            continue
        entries.append({"name": item.name, "is_dir": item.is_dir()})
    return {"path": str(path), "exists": True, "entries": entries}


def _not_run(reason: str) -> dict:
    return {"status": "not_run", "measured": False, "reason": reason, "summary": reason}


def _problem(severity: str, code: str, message: str, **extra: object) -> dict:
    item: dict = {"severity": severity, "code": code, "message": message}
    item.update(extra)
    return item


def _new_totals() -> dict:
    return {
        "parsed_rows": 0,
        "corrupt_rows": 0,
        "blank_labels": 0,
        "benign": 0,
        "malicious": 0,
        "rows_no_finite_feature": 0,
        "infinite_values": 0,
        "non_numeric_values": 0,
        "missing_feature_cells": 0,
        "unparseable_timestamps": 0,
        "timestamp_rows": 0,
        "source_usable": 0,
        "source_rows": 0,
        "dest_usable": 0,
        "dest_rows": 0,
        "exact_duplicates": 0,
        "pipeline_duplicates": 0,
        "duplicate_examples": [],
        "invalid_examples": [],
        "label_counts": Counter(),
        "label_overflow": 0,
        "unrecognized": Counter(),
        "exact_seen": set(),
        "pipeline_seen": set(),
        "sources": set(),
        "dests": set(),
        "source_labels": {},
        "source_truncated": False,
        "dest_truncated": False,
        "flow_ids": set(),
        "flow_id_repeats": 0,
        "flow_truncated": False,
        "per_feature_infinite": Counter(),
        "per_feature_non_numeric": Counter(),
        "per_feature_missing": Counter(),
    }


def _merge_totals(target: dict, source: dict) -> None:
    for key in (
        "parsed_rows",
        "corrupt_rows",
        "blank_labels",
        "benign",
        "malicious",
        "rows_no_finite_feature",
        "infinite_values",
        "non_numeric_values",
        "missing_feature_cells",
        "unparseable_timestamps",
        "timestamp_rows",
        "source_usable",
        "source_rows",
        "dest_usable",
        "dest_rows",
        "exact_duplicates",
        "pipeline_duplicates",
        "label_overflow",
        "flow_id_repeats",
    ):
        target[key] += source[key]
    for key in (
        "label_counts",
        "unrecognized",
        "per_feature_infinite",
        "per_feature_non_numeric",
        "per_feature_missing",
    ):
        target[key].update(source[key])
    for digest in source["exact_seen"]:
        if digest in target["exact_seen"]:
            target["exact_duplicates"] += 1
        else:
            target["exact_seen"].add(digest)
    for digest in source["pipeline_seen"]:
        if digest in target["pipeline_seen"]:
            target["pipeline_duplicates"] += 1
        else:
            target["pipeline_seen"].add(digest)
    for key in ("sources", "dests"):
        target[key].update(source[key])
    for flow in source["flow_ids"]:
        if flow in target["flow_ids"]:
            target["flow_id_repeats"] += 1
        else:
            target["flow_ids"].add(flow)
    for ip, labels in source["source_labels"].items():
        target["source_labels"].setdefault(ip, set()).update(labels)
    for key in ("duplicate_examples", "invalid_examples"):
        for item in source[key]:
            _remember(target[key], item)
    for key in ("source_truncated", "dest_truncated", "flow_truncated"):
        target[key] = target[key] or source[key]


def _scan_file(path: Path, totals: dict) -> dict:
    problems: list[dict] = []
    sha = file_sha256(path)
    size = path.stat().st_size
    summary = {
        "name": path.name,
        "bytes": size,
        "sha256": sha,
        "completed": False,
        "utf8": True,
        "parsed_rows": 0,
        "corrupt_rows": 0,
        "package_guess": "unrecognized",
    }
    try:
        header, renamed, dropped = _header(path)
    except UnicodeDecodeError:
        summary["utf8"] = False
        problems.append(
            _problem("blocking", "not_utf8", f"{path.name} is not UTF-8. Row counts were not used.")
        )
        return {"summary": summary, "schema": None, "problems": problems}
    except DatasetValidationError as exc:
        problems.append(_problem("blocking", "header_invalid", f"{path.name}: {exc.message}"))
        return {"summary": summary, "schema": None, "problems": problems}

    kept = [name for name in renamed if not name.endswith("__drop") and "__dup" not in name]
    index = {name: position for position, name in enumerate(renamed) if name in kept}
    raw_dupes = _raw_duplicates(header)
    if raw_dupes:
        problems.append(
            _problem(
                "warning",
                "duplicate_header",
                f"{path.name} repeats header cells: {', '.join(raw_dupes)}.",
            )
        )
    normalized_dupes = [name for name in dropped if name not in DROPPED_DUPLICATE_COLUMNS]
    known_dupes = [name for name in dropped if name in DROPPED_DUPLICATE_COLUMNS]
    if known_dupes:
        problems.append(
            _problem(
                "info",
                "known_duplicate_column",
                f"{path.name} has the CICFlowMeter duplicate column(s) "
                + ", ".join(known_dupes)
                + ". The loader keeps the first and drops the copy. The file was not rewritten.",
            )
        )
    if normalized_dupes:
        problems.append(
            _problem(
                "warning",
                "duplicate_header",
                f"{path.name} collapses repeated normalized names: {', '.join(normalized_dupes)}.",
            )
        )
    whitespace = sum(1 for cell in header if cell != cell.strip())
    if whitespace:
        problems.append(
            _problem(
                "info",
                "header_whitespace",
                f"{path.name} has {whitespace} header cell(s) with leading or trailing space. "
                "The loader strips them. The file was not rewritten.",
            )
        )
    features = [name for name in KNOWN_NUMERIC_FEATURES if name in index]
    if "label" not in index:
        problems.append(_problem("blocking", "missing_label", f"{path.name} has no Label column."))
    if not features:
        problems.append(
            _problem(
                "blocking",
                "missing_numeric_features",
                f"{path.name} has none of the known CICFlowMeter numeric features.",
            )
        )
    identity_present = [
        name
        for name in ("flow_id", "source_ip", "source_port", "destination_ip", "timestamp")
        if name in index
    ]
    identity_missing = [
        name
        for name in ("flow_id", "source_ip", "source_port", "destination_ip", "timestamp")
        if name not in index
    ]
    if "source_ip" in index and "destination_ip" in index:
        package = "generated_labelled_flows_shape"
    elif "label" in index and features:
        package = "machine_learning_csv_shape"
    else:
        package = "unrecognized"
    unknown = [
        name
        for name in kept
        if name not in set(KNOWN_NUMERIC_FEATURES)
        and name not in IDENTIFIER_COLUMNS
        and name != "label"
    ]
    if unknown:
        problems.append(
            _problem(
                "info",
                "unexpected_columns",
                f"{path.name} has columns the loader would drop: {', '.join(unknown)}.",
            )
        )
    schema = {
        "name": path.name,
        "kept": kept,
        "features": features,
        "index": index,
        "width": len(renamed),
        "package": package,
        "identity_present": identity_present,
        "identity_missing": identity_missing,
        "has_source_ip": "source_ip" in index,
        "has_destination_ip": "destination_ip" in index,
    }
    local = _new_totals()
    try:
        parsed, corrupt, capped = _scan_rows(path, schema, local)
    except UnicodeDecodeError:
        summary["utf8"] = False
        problems.append(
            _problem(
                "blocking",
                "not_utf8",
                f"{path.name} is not UTF-8. Partial rows were discarded and are not in the totals.",
            )
        )
        return {"summary": summary, "schema": None, "problems": problems}
    _merge_totals(totals, local)
    if capped:
        problems.append(
            _problem(
                "blocking",
                "row_cap",
                f"{path.name} reached the loader row cap of {ABSOLUTE_MAX_DATASET_ROWS}. "
                "Later rows were not read.",
            )
        )
    summary["completed"] = True
    summary["parsed_rows"] = parsed
    summary["corrupt_rows"] = corrupt
    summary["package_guess"] = package
    if corrupt:
        problems.append(
            _problem(
                "warning",
                "corrupt_rows",
                f"{path.name} has {corrupt} row(s) whose field count does not match the header. "
                "They were counted and not repaired.",
            )
        )
    if parsed == 0:
        problems.append(
            _problem(
                "blocking",
                "no_data_rows",
                f"{path.name} has a header and no usable data rows.",
            )
        )
    return {"summary": summary, "schema": schema, "problems": problems}


def _header(path: Path) -> tuple[list[str], list[str], list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        header = next(rows, None)
    if header is None:
        raise DatasetValidationError(f"{path.name} is empty.")
    if not any(cell.strip() for cell in header):
        raise DatasetValidationError(f"{path.name} has no header.")
    normalized = [normalize_column_name(cell) for cell in header]
    if any(not column for column in normalized):
        raise DatasetValidationError(f"{path.name} has an empty column name.")
    renamed, dropped = dedupe_column_names(normalized)
    return header, renamed, dropped


def _raw_duplicates(header: list[str]) -> list[str]:
    counts = Counter(cell.strip() for cell in header if cell.strip())
    return sorted(name for name, count in counts.items() if count > 1)


def _scan_rows(path: Path, schema: dict, totals: dict) -> tuple[int, int, bool]:
    parsed = 0
    corrupt = 0
    capped = False
    index: dict[str, int] = schema["index"]
    features: list[str] = schema["features"]
    width = schema["width"]
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for record_index, row in enumerate(reader):
            if totals["parsed_rows"] + totals["corrupt_rows"] >= ABSOLUTE_MAX_DATASET_ROWS:
                capped = True
                break
            if row == []:
                continue
            if len(row) != width:
                corrupt += 1
                totals["corrupt_rows"] += 1
                continue
            parsed += 1
            totals["parsed_rows"] += 1
            _accumulate_row(path.name, record_index, row, index, features, totals)
    return parsed, corrupt, capped


def _accumulate_row(
    name: str,
    record_index: int,
    row: list[str],
    index: dict[str, int],
    features: list[str],
    totals: dict,
) -> None:
    exact = hashlib.sha256("\x1f".join(row).encode("utf-8", "replace")).digest()
    if exact in totals["exact_seen"]:
        totals["exact_duplicates"] += 1
        _remember(
            totals["duplicate_examples"],
            {"file": name, "record_index": record_index, "kind": "exact"},
        )
    else:
        totals["exact_seen"].add(exact)

    label_text = row[index["label"]] if "label" in index else ""
    blank = _label_missing(label_text)
    finite_features = 0
    tokens: dict[str, str] = {}
    for feature in features:
        raw = row[index[feature]]
        kind, token = _numeric_kind(raw)
        tokens[feature] = token
        if kind == "infinite":
            totals["infinite_values"] += 1
            totals["per_feature_infinite"][feature] += 1
            _remember(
                totals["invalid_examples"],
                {"file": name, "record_index": record_index, "column": feature, "kind": "infinite"},
            )
        elif kind == "non_numeric":
            totals["non_numeric_values"] += 1
            totals["per_feature_non_numeric"][feature] += 1
            _remember(
                totals["invalid_examples"],
                {
                    "file": name,
                    "record_index": record_index,
                    "column": feature,
                    "kind": "non_numeric",
                },
            )
        elif kind == "missing":
            totals["missing_feature_cells"] += 1
            totals["per_feature_missing"][feature] += 1
        else:
            finite_features += 1
    if "timestamp" in index:
        totals["timestamp_rows"] += 1
        if parse_timestamp(row[index["timestamp"]]) is None and row[index["timestamp"]].strip():
            totals["unparseable_timestamps"] += 1
    source = _ip(row, index, "source_ip")
    dest = _ip(row, index, "destination_ip")
    if "source_ip" in index:
        totals["source_rows"] += 1
        if source is None:
            pass
        else:
            totals["source_usable"] += 1
            _add_ip(totals, "sources", "source_truncated", source)
    if "destination_ip" in index:
        totals["dest_rows"] += 1
        if dest is not None:
            totals["dest_usable"] += 1
            _add_ip(totals, "dests", "dest_truncated", dest)
    if "flow_id" in index:
        flow = row[index["flow_id"]].strip()
        if flow:
            if len(totals["flow_ids"]) >= _UNIQUE_IP_CAP and flow not in totals["flow_ids"]:
                totals["flow_truncated"] = True
            elif flow in totals["flow_ids"]:
                totals["flow_id_repeats"] += 1
            else:
                totals["flow_ids"].add(flow)

    if blank:
        totals["blank_labels"] += 1
        _count_label(totals, "(blank)")
        return
    binary, original, unrecognized = normalize_label(label_text)
    _count_label(totals, original or binary)
    if unrecognized:
        totals["unrecognized"][original] += 1
    if binary == "BENIGN":
        totals["benign"] += 1
    else:
        totals["malicious"] += 1
    if finite_features == 0 and features:
        totals["rows_no_finite_feature"] += 1
        return
    if source is not None:
        labels = totals["source_labels"].setdefault(source, set())
        labels.add(binary)
    identity_order = (
        "source_ip",
        "destination_ip",
        "source_port",
        "destination_port",
        "protocol",
        "timestamp",
    )
    parts: list[str] = []
    for column in identity_order:
        if column not in index:
            continue
        if column in features:
            parts.append(tokens[column])
        else:
            parts.append(row[index[column]].strip())
    for feature in features:
        parts.append(tokens[feature])
    parts.append(binary)
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8", "replace")).digest()
    if digest in totals["pipeline_seen"]:
        totals["pipeline_duplicates"] += 1
        _remember(
            totals["duplicate_examples"],
            {"file": name, "record_index": record_index, "kind": "pipeline_key"},
        )
    else:
        totals["pipeline_seen"].add(digest)


def _label_missing(value: str) -> bool:
    stripped = value.strip()
    return stripped == "" or stripped.lower() in {"nan", "<na>"}


def _numeric_kind(value: str) -> tuple[str, str]:
    text = value.strip()
    if text == "":
        return "missing", "<na>"
    try:
        number = float(text)
    except ValueError:
        return "non_numeric", "<na>"
    if not math.isfinite(number):
        return "infinite", "<na>"
    return "finite", repr(number)


def _ip(row: list[str], index: dict[str, int], column: str) -> str | None:
    if column not in index:
        return None
    text = row[index[column]].strip()
    if text.lower() in _UNUSABLE_IP:
        return None
    return text


def _add_ip(totals: dict, key: str, flag: str, value: str) -> None:
    bucket: set[str] = totals[key]
    if value in bucket:
        return
    if len(bucket) >= _UNIQUE_IP_CAP:
        totals[flag] = True
        return
    bucket.add(value)


def _count_label(totals: dict, label: str) -> None:
    counts: Counter = totals["label_counts"]
    if label not in counts and len(counts) >= _LABEL_LIMIT:
        totals["label_overflow"] += 1
        return
    counts[label] += 1


def _remember(bucket: list[dict], item: dict) -> None:
    if len(bucket) < _EXAMPLE_LIMIT:
        bucket.append(item)


def _mark_published(report: dict, files: list[dict], problems: list[dict]) -> None:
    found = {item["name"] for item in files}
    for entry in report["published_flow_files"]:
        entry["found"] = entry["name"] in found
    missing = [entry["name"] for entry in report["published_flow_files"] if not entry["found"]]
    if missing:
        problems.append(
            _problem(
                "warning",
                "published_file_set_incomplete",
                "These usual GeneratedLabelledFlows names were not in the directory: "
                + ", ".join(missing)
                + ".",
            )
        )
    problems.append(
        _problem(
            "info",
            "provenance_unconfirmed",
            "SHA-256 values identify the files that were read. "
            "This repository does not carry the UNB checksum list, so those hashes do not "
            "prove the files are the published CICIDS2017 archive.",
        )
    )


def _compare_schemas(schemas: list[dict], problems: list[dict]) -> None:
    if len(schemas) < 2:
        return
    first = schemas[0]["kept"]
    for schema in schemas[1:]:
        if schema["kept"] != first:
            problems.append(
                _problem(
                    "warning",
                    "schema_mismatch",
                    f"{schema['name']} does not have the same kept columns as {schemas[0]['name']}.",
                )
            )
            return


def _leakage(
    files: list[Path],
    schemas: list[dict],
    totals: dict,
    seed: int,
    train_fraction: float,
    validation_fraction: float,
) -> dict:
    problems: list[dict] = []
    has_source = any(item["has_source_ip"] for item in schemas)
    has_dest = any(item["has_destination_ip"] for item in schemas)
    source_fraction = (
        totals["source_usable"] / totals["source_rows"] if totals["source_rows"] else 0.0
    )
    dest_fraction = totals["dest_usable"] / totals["dest_rows"] if totals["dest_rows"] else 0.0
    strategy = (
        "source_ip_group"
        if has_source and source_fraction >= 0.5
        else "stratified_row_no_session_key"
    )
    if not has_source or not has_dest:
        problems.append(
            _problem(
                "warning",
                "retrieval_unavailable",
                "Source IP or Destination IP is absent. Relational retrieval is unavailable. "
                "A split without a usable source IP is stratified_row_no_session_key.",
            )
        )
    mixed = sum(
        1 for labels in totals["source_labels"].values() if labels == {"BENIGN", "MALICIOUS"}
    )
    group_counts = {"BENIGN": 0, "MALICIOUS": 0}
    for labels in totals["source_labels"].values():
        group_counts["MALICIOUS" if "MALICIOUS" in labels else "BENIGN"] += 1
    split_info = None
    overlap = None
    if strategy == "source_ip_group" and totals["source_labels"]:
        frame = pd.DataFrame(
            [
                {
                    "source_ip": ip,
                    "source_row": index,
                    "source_file": "group",
                    "label_binary": "MALICIOUS" if "MALICIOUS" in labels else "BENIGN",
                }
                for index, (ip, labels) in enumerate(sorted(totals["source_labels"].items()))
            ]
        )
        try:
            assigned, split_info = assign_dataset_splits(
                frame,
                seed=seed,
                train_fraction=train_fraction,
                validation_fraction=validation_fraction,
            )
        except DatasetValidationError as exc:
            problems.append(_problem("blocking", "split_rejected", exc.message))
        else:
            groups = {
                name: set(assigned.loc[assigned["split"] == name, "group_id"])
                for name in ("train", "validation", "test")
            }
            for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
                if groups[left] & groups[right]:
                    problems.append(
                        _problem(
                            "blocking",
                            "group_overlap",
                            f"A source group was assigned to both {left} and {right}.",
                        )
                    )
            if has_dest:
                mapping = dict(
                    zip(assigned["group_id"].astype(str), assigned["split"], strict=True)
                )
                overlap = _destination_overlap(files, schemas, mapping)
                if overlap > 0:
                    problems.append(
                        _problem(
                            "info",
                            "destination_hosts_cross_splits",
                            f"{overlap} destination IP(s) appear in more than one split. "
                            "The pipeline groups by source IP only. This count is a limitation, "
                            "not a repaired split.",
                        )
                    )
    elif strategy == "stratified_row_no_session_key":
        problems.append(
            _problem(
                "warning",
                "non_session_aware_split",
                "The loader would use stratified_row_no_session_key. "
                "Metrics from that split must not be described as session-aware.",
            )
        )
    feature_names = schemas[0]["features"] if schemas else []
    if "destination_port" in feature_names or "protocol" in feature_names:
        problems.append(
            _problem(
                "info",
                "service_proxy_features",
                "Destination port and protocol stay in the model matrix. "
                "Destination port can stand in for a service a CICIDS2017 attack script uses.",
            )
        )
    blocked = [name for name in feature_names if name in IDENTIFIER_COLUMNS or name == "label"]
    if blocked:
        problems.append(
            _problem(
                "blocking",
                "label_or_identifier_in_features",
                "The numeric feature list includes identifiers or a label: "
                + ", ".join(blocked)
                + ".",
            )
        )
    return {
        "problems": problems,
        "strategy": strategy,
        "source_fraction": source_fraction,
        "dest_fraction": dest_fraction,
        "group_counts": group_counts,
        "mixed_source_ips": mixed,
        "split": split_info,
        "destination_ips_in_more_than_one_split": overlap,
        "unique_source_ips": None if totals["source_truncated"] else len(totals["sources"]),
        "unique_destination_ips": None if totals["dest_truncated"] else len(totals["dests"]),
        "unique_source_exact": not totals["source_truncated"],
        "unique_destination_exact": not totals["dest_truncated"],
    }


def _destination_overlap(files: list[Path], schemas: list[dict], mapping: dict[str, str]) -> int:
    by_name = {item["name"]: item for item in schemas}
    bits = {"train": 1, "validation": 2, "test": 4}
    seen: dict[str, int] = {}
    for path in files:
        schema = by_name.get(path.name)
        if (
            schema is None
            or "destination_ip" not in schema["index"]
            or "source_ip" not in schema["index"]
        ):
            continue
        width = schema["width"]
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            next(reader, None)
            for row in reader:
                if len(row) != width:
                    continue
                source = _ip(row, schema["index"], "source_ip")
                dest = _ip(row, schema["index"], "destination_ip")
                if source is None or dest is None:
                    continue
                split = mapping.get(source)
                if split is None:
                    continue
                seen[dest] = seen.get(dest, 0) | bits[split]
    return sum(1 for value in seen.values() if value.bit_count() > 1)


def _compatibility(
    files: list[dict], totals: dict, leakage: dict, problems: list[dict]
) -> tuple[bool, bool]:
    blocking_codes = {item["code"] for item in problems if item["severity"] == "blocking"}
    hard = blocking_codes & {
        "not_utf8",
        "header_invalid",
        "missing_label",
        "missing_numeric_features",
        "no_data_rows",
        "split_rejected",
        "group_overlap",
        "label_or_identifier_in_features",
        "byte_cap",
        "row_cap",
    }
    total_bytes = sum(int(item["bytes"]) for item in files)
    total_rows = totals["parsed_rows"] + totals["corrupt_rows"]
    if total_bytes > ABSOLUTE_MAX_DATASET_BYTES:
        problems.append(
            _problem(
                "blocking",
                "byte_cap",
                f"The files total {total_bytes} bytes, above the loader cap of {ABSOLUTE_MAX_DATASET_BYTES}.",
            )
        )
        hard.add("byte_cap")
    if total_rows > ABSOLUTE_MAX_DATASET_ROWS:
        problems.append(
            _problem(
                "blocking",
                "row_cap",
                f"Parsed and corrupt rows total {total_rows}, above the loader cap of {ABSOLUTE_MAX_DATASET_ROWS}.",
            )
        )
        hard.add("row_cap")
    usable = totals["parsed_rows"] - totals["blank_labels"] - totals["rows_no_finite_feature"]
    if files and usable <= 0:
        problems.append(
            _problem(
                "blocking",
                "no_rows_after_cleaning",
                "No rows would remain after the loader's cleaning rules.",
            )
        )
        hard.add("no_rows_after_cleaning")
    if totals["blank_labels"]:
        problems.append(
            _problem(
                "warning",
                "blank_labels",
                f"{totals['blank_labels']} row(s) have a blank label. "
                "The loader drops them. They were not given a guessed class, and the file was not changed.",
            )
        )
    if totals["infinite_values"]:
        problems.append(
            _problem(
                "warning",
                "infinite_values",
                f"{totals['infinite_values']} feature cell(s) are infinite. "
                "The loader would replace them with missing values. The file was not changed.",
            )
        )
    if totals["non_numeric_values"]:
        problems.append(
            _problem(
                "warning",
                "non_numeric_values",
                f"{totals['non_numeric_values']} feature cell(s) are not numeric. "
                "The loader would coerce them to missing values. The file was not changed.",
            )
        )
    if totals["exact_duplicates"] or totals["pipeline_duplicates"]:
        problems.append(
            _problem(
                "warning",
                "duplicate_records",
                f"{totals['exact_duplicates']} exact extra row(s) and "
                f"{totals['pipeline_duplicates']} extra row(s) match the loader's duplicate key "
                "(identity, numeric features, and binary label; flow id is not part of that key). "
                "The file was not changed.",
            )
        )
    if totals["unrecognized"]:
        names = ", ".join(sorted(totals["unrecognized"]))
        problems.append(
            _problem(
                "warning",
                "unrecognized_labels",
                "Labels outside the published CICIDS2017 names would be mapped to MALICIOUS "
                f"and kept: {names}. The file was not changed.",
            )
        )
    if totals["rows_no_finite_feature"]:
        problems.append(
            _problem(
                "warning",
                "rows_without_features",
                f"{totals['rows_no_finite_feature']} labeled row(s) have no finite feature value. "
                "The loader would drop them. The file was not changed.",
            )
        )
    if totals["unparseable_timestamps"]:
        problems.append(
            _problem(
                "info",
                "unparseable_timestamps",
                f"{totals['unparseable_timestamps']} timestamp cell(s) did not match the loader's formats. "
                "The temporal relationship would be unavailable for those rows.",
            )
        )
    if totals["flow_id_repeats"]:
        problems.append(
            _problem(
                "info",
                "repeated_flow_ids",
                f"{totals['flow_id_repeats']} flow id value(s) repeat. "
                "A flow id is not treated as a unique key.",
            )
        )
    pipeline_ok = not hard and all(item["completed"] for item in files) and bool(files)
    retrieval_ok = (
        pipeline_ok and leakage["strategy"] == "source_ip_group" and leakage["dest_fraction"] > 0
    )
    return pipeline_ok, retrieval_ok


def _checks(
    files: list[dict],
    schemas: list[dict],
    totals: dict,
    leakage: dict,
    compatible: bool,
    retrieval: bool,
) -> dict:
    label_counts = {str(key): int(value) for key, value in totals["label_counts"].items()}
    return {
        "files": {
            "status": "measured",
            "measured": True,
            "summary": f"{len(files)} CSV file(s) opened. Parsing success is not validity.",
            "count": len(files),
        },
        "schemas": {
            "status": "measured",
            "measured": True,
            "summary": "Kept columns after the loader's name normalization: "
            + (
                ", ".join(schemas[0]["kept"])
                if len(schemas) == 1
                else f"{len(schemas)} files compared."
            ),
            "kept_columns": [item["kept"] for item in schemas],
        },
        "required_columns": {
            "status": "measured",
            "measured": True,
            "summary": "Label is required. At least one known numeric feature is required for ingest. "
            "Source IP and destination IP are required for a retrieval experiment.",
            "per_file": [
                {
                    "name": item["name"],
                    "features": item["features"],
                    "identity_present": item["identity_present"],
                    "identity_missing": item["identity_missing"],
                }
                for item in schemas
            ],
        },
        "duplicate_headers": {
            "status": "measured",
            "measured": True,
            "summary": "Duplicate raw headers and normalized names are listed in the problems.",
        },
        "missing_and_invalid_values": {
            "status": "measured",
            "measured": True,
            "summary": (
                f"Missing feature cells {totals['missing_feature_cells']}, "
                f"non-numeric {totals['non_numeric_values']}, "
                f"infinite {totals['infinite_values']}. "
                "These counts were not written back to the CSV."
            ),
            "missing_feature_cells": totals["missing_feature_cells"],
            "non_numeric_values": totals["non_numeric_values"],
            "infinite_values": totals["infinite_values"],
            "per_feature_infinite": dict(totals["per_feature_infinite"]),
            "per_feature_non_numeric": dict(totals["per_feature_non_numeric"]),
            "per_feature_missing": dict(totals["per_feature_missing"]),
            "examples": totals["invalid_examples"],
        },
        "class_distribution": {
            "status": "measured",
            "measured": True,
            "summary": "Original label strings, after the loader's strip. Blank labels are '(blank)' and are not a class.",
            "counts": label_counts,
            "truncated_extra_rows": totals["label_overflow"],
        },
        "benign_and_malicious_counts": {
            "status": "measured",
            "measured": True,
            "summary": (
                "Binary counts use the documented map: the text benign becomes BENIGN, "
                "and every other non-blank label becomes MALICIOUS. Blank labels are excluded. "
                "The CSV was not rewritten."
            ),
            "BENIGN": totals["benign"],
            "MALICIOUS": totals["malicious"],
            "blank_excluded": totals["blank_labels"],
        },
        "duplicate_records": {
            "status": "measured",
            "measured": True,
            "summary": (
                f"Exact extra rows {totals['exact_duplicates']}. "
                f"Loader-key extra rows {totals['pipeline_duplicates']}."
            ),
            "exact_duplicates": totals["exact_duplicates"],
            "pipeline_duplicates": totals["pipeline_duplicates"],
            "examples": totals["duplicate_examples"],
        },
        "ip_availability": {
            "status": "measured",
            "measured": True,
            "summary": (
                f"Usable source-IP fraction {leakage['source_fraction']:.4f}. "
                f"Usable destination-IP fraction {leakage['dest_fraction']:.4f}."
            ),
            "source_usable_fraction": leakage["source_fraction"],
            "destination_usable_fraction": leakage["dest_fraction"],
            "unique_source_ips": leakage["unique_source_ips"],
            "unique_destination_ips": leakage["unique_destination_ips"],
        },
        "potential_data_leakage": {
            "status": "measured",
            "measured": True,
            "summary": (
                f"Split the loader would use: {leakage['strategy']}. "
                f"Source groups by any-malicious rule: {leakage['group_counts']}. "
                f"Source IPs with both classes: {leakage['mixed_source_ips']}. "
                "Labels are excluded from the numeric feature list. "
                "Destination hosts are not the split key."
            ),
            "split_strategy": leakage["strategy"],
            "group_counts": leakage["group_counts"],
            "mixed_source_ips": leakage["mixed_source_ips"],
            "destination_ips_in_more_than_one_split": leakage[
                "destination_ips_in_more_than_one_split"
            ],
            "split": _public_split(leakage["split"]),
        },
        "pipeline_compatibility": {
            "status": "measured",
            "measured": True,
            "summary": (
                f"pipeline_compatible={str(compatible).lower()}. "
                f"retrieval_experiment_compatible={str(retrieval).lower()}. "
                "Compatibility is not a claim that the files are the published archive."
            ),
            "pipeline_compatible": compatible,
            "retrieval_experiment_compatible": retrieval,
        },
    }


def _public_split(info: dict | None) -> dict | None:
    if info is None:
        return None
    return {
        "split_strategy": info.get("split_strategy"),
        "seed": info.get("seed"),
        "train_fraction": info.get("train_fraction"),
        "validation_fraction": info.get("validation_fraction"),
        "group_counts": info.get("group_counts"),
        "split_counts": info.get("split_counts"),
    }
