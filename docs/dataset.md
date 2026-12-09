# CICIDS2017

The files are not in this repository. Nothing in the test suite is a CICIDS2017 result. A successful ingest of a synthetic or unrelated CSV is not a CICIDS result either. The metadata records the hashes and the strategy that actually ran.

## Ingest

1. Unpack `GeneratedLabelledFlows` when the run needs IP relationships. Use `MachineLearningCSV` only when a baseline without retrieval is enough.
2. Place the CSVs under `VERITY_DATA_DIR`, for example `data/cicids2017/`.
3. Inspect, then register:

```bash
python scripts/validate_cicids2017.py --csv data/cicids2017
python scripts/inspect_dataset.py --csv data/cicids2017
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42
```

`validate_cicids2017.py` only reads. It writes `docs/reports/cicids2017-dataset-validation.md` and the JSON beside it. It does not train, and a successful parse is not treated as proof that the files are the published archive.

`train_baseline.py` ingests and fits. To ingest without training:

```bash
curl -s -X POST http://127.0.0.1:8741/api/v1/datasets/cicids2017/ingest \
  -H 'Content-Type: application/json' \
  -d '{"relative_path":"cicids2017","name":"CICIDS2017","seed":42}'
```

The path is relative to `VERITY_DATA_DIR`. Absolute paths, `..`, and a CSV symlink that leaves that directory are rejected. The server does not accept a multipart upload. Ingest is synchronous. The response is the dataset record when preparation finishes, including class counts, the split strategy, warnings, and limitations. There is no published score in that response.

`GET /api/v1/datasets/cicids2017/status` returns the same record later.

## Source

Canadian Institute for Cybersecurity, University of New Brunswick.

Sharafaldin, I., Lashkari, A. H., and Ghorbani, A. A. “Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization.” ICISSP, 2018.

The capture window described by the publishers is Monday 3 July 2017 through Friday 7 July 2017. Monday is benign. Later days add attack tools. VERITY does not redistribute the files.

Two public CSV packages exist:

| Package | Identity columns | Use in VERITY |
| --- | --- | --- |
| GeneratedLabelledFlows | Flow ID, Source IP, Source Port, Destination IP, Destination Port, Protocol, Timestamp, then CICFlowMeter statistics, Label | Training and relational retrieval |
| MachineLearningCSV | Statistics and Label, typically starting at Destination Port | Training only. Retrieval is disabled and the split is marked not session-aware |

Column names are stripped, lowercased, and turned into snake case before pandas renames a duplicate header. `Flow Bytes/s` becomes `flow_bytes_s`. A repeated header keeps the first column and drops the later copies. The known second `Fwd Header Length` (`Fwd Header Length.1`) is dropped and recorded. `CWR Flag Count` is accepted as an alias of the published `CWE Flag Count` spelling; if both spellings are present, the first one is kept.

## Label

The task label is binary.

- Normalized text `benign` becomes `BENIGN`.
- Every other non-empty label becomes `MALICIOUS`.
- The original string is kept for audit and is not a model input.

Published attack names that are recognized, after case and dash normalization, include FTP-Patator, SSH-Patator, DoS Hulk, DoS GoldenEye, DoS slowloris, DoS Slowhttptest, Heartbleed, Web Attack (Brute Force, XSS, SQL injection), Infiltration, Bot, PortScan, and DDoS. Other non-benign strings are still mapped to `MALICIOUS` and listed as unrecognized so a bad file is visible.

Blank labels are dropped. A row whose field count does not match the header is skipped and counted. It is not repaired, and it is not given a guessed label. Infinite feature values, including the text `inf`, are replaced with missing values and counted. A feature cell that is not numeric is coerced to missing and counted. Exact duplicate rows on the identity, features, and binary label are dropped, keeping the first. Rows whose features are all missing are dropped. An empty file, or a header with no data rows, is rejected. Median imputation happens later, inside the training pipeline, fit on the training split only.

## Features

Unexpected columns are named in the dataset metadata and then dropped. They are not model features and they are not evidence fields.

Model features are the known numeric CICFlowMeter fields that are present and that vary in the training split, in the order of that known list. Excluded from the matrix:

- flow id, source IP, destination IP, source port, timestamp
- the label and the original label

Destination port and protocol stay. Destination port can stand in for a service that a particular attack script uses in this dataset. That is a shortcut, and it is listed on the model limitations. It is not the same as putting the label column into the matrix.

## Splits

Default fractions are 0.70 train, 0.15 validation, 0.15 test. The seed is stored.

When at least half of the rows have a source IP, the split key is the source IP. Every flow from that IP goes to one split. Groups are stratified by whether the group contains any malicious flow. Each class needs at least three groups so train, validation, and test can each receive one.

This blocks a host from appearing on both sides of the fit. It does not block a destination host from appearing in more than one split. CICIDS2017 also concentrates attack tools on a few source addresses, so an entire tool can fall into one split. Both limits are written into dataset metadata.

Without source IPs, each row is its own group and the strategy is `stratified_row_no_session_key`. Metrics from that split must not be described as session-aware.

The same split column is used for training, calibration, evaluation, and for the evidence pool of an investigation. Test investigations do not retrieve training flows.

## Retrieval relationships that exist

A flow can be tied to other flows by:

- the same source IP
- the same destination IP
- the same source and destination IP
- a capture-clock window around flows that already share an endpoint

There are no user, host, or endpoint-process fields in this dataset. VERITY does not simulate them.

## Timestamps and other data-quality notes

The CSV timestamps are often minute-resolution and have been reported, in public discussion of the dataset, to disagree with the PCAP clock. VERITY parses several day-first and ISO formats. A parsed value is a naive capture-clock reading used only to order and window flows. It is not labeled as verified UTC. Unparseable timestamps simply make the temporal relationship unavailable.

Class imbalance is reported as counts and as the malicious fraction. It is not "fixed" by resampling. The logistic regression uses `class_weight="balanced"` instead, and that choice is stored on the model.

Evidence ids are a SHA-256 prefix of source file name, original row number, and flow id. They are stable for a given file layout. They are not a claim that the flow id alone is unique; flow ids repeat.

## What is not in scope

LANL, or any dataset that is not a CICFlowMeter-style table, is not loaded. Adding one requires its own column contract and its own leakage note. Do not point the CICIDS loader at an unrelated CSV and interpret a successful binary fit as a CICIDS result. The metadata records the file hashes and the strategy that actually ran.
