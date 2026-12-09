# CICIDS2017 dataset validation

Checked 2026-12-09T02:10:19Z. Path `data/cicids2017`.

This check is read-only. Original files were not modified, no record was dropped from a file, no label was rewritten on disk, and no model was trained.

A successful CSV parse is not dataset validity. This repository has no UNB checksum list, so a filename match would not prove that the bytes are the published archive.

## Verdict

| Field | Value |
| --- | --- |
| status | blocked |
| csv_parsing_succeeded | false |
| pipeline_compatible | false |
| retrieval_experiment_compatible | false |
| provenance_confirmed | false |
| dataset_valid | false |
| research_ready | false |
| stopped | true |

Dataset path does not exist inside the data directory.

## Problems

| Severity | Code | Message |
| --- | --- | --- |
| blocking | `no_csv_files` | Dataset path does not exist inside the data directory. |

## Files

Data directory `data` has no dataset files. Hidden entries such as `.gitkeep` are not listed.

Published GeneratedLabelledFlows names found: none.
Not found: Monday-WorkingHours.pcap_ISCX.csv, Tuesday-WorkingHours.pcap_ISCX.csv, Wednesday-workingHours.pcap_ISCX.csv, Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv, Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv, Friday-WorkingHours-Morning.pcap_ISCX.csv, Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv, Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv.

No CSV file was opened.

## Checks

### Files

Not measured. Dataset path does not exist inside the data directory.

### Schemas

Not measured. Dataset path does not exist inside the data directory.

### Required columns

Not measured. Dataset path does not exist inside the data directory.

### Duplicate headers

Not measured. Dataset path does not exist inside the data directory.

### Missing and invalid values

Not measured. Dataset path does not exist inside the data directory.

### Class distribution

Not measured. Dataset path does not exist inside the data directory.

### BENIGN and MALICIOUS counts

Not measured. Dataset path does not exist inside the data directory.

### Duplicate records

Not measured. Dataset path does not exist inside the data directory.

### IP availability

Not measured. Dataset path does not exist inside the data directory.

### Potential data leakage

Not measured. Dataset path does not exist inside the data directory.

### Pipeline compatibility

Not measured. Dataset path does not exist inside the data directory.

## Stop

Validation stopped here. Training, the four experimental conditions, and a statistical comparison were not started from this check.

Reproduce this report with:

```bash
python scripts/validate_cicids2017.py --csv data/cicids2017
```
