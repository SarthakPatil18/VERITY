# Real-data readiness

Checked 8 December 2026, 10:15 pm IST. This is an operator checklist for a later CICIDS2017 run. It does not contain a CICIDS2017 result. No CICIDS file was loaded. `data/cicids2017` is not in this tree.

The checks that ran are the synthetic suite and the static contracts in the code. A synthetic pass means the pipeline behaved as specified on the fixture. It does not mean the published dataset was scored.

## What was executed

```text
$ .venv/bin/python -m pytest --tb=line -q
PYTEST_EXIT:0
COLLECTED 135

$ .venv/bin/ruff check app tests scripts alembic
All checks passed!

$ .venv/bin/ruff format --check app tests scripts alembic
135 files already formatted

$ .venv/bin/mypy app
Success: no issues found in 97 source files

$ test for data/cicids2017
CICIDS_DIR:absent
```

Python was 3.12.3. No application behavior was changed.

## Synthetic fixture and a real run

| | Synthetic fixture | Real CICIDS2017 |
| --- | --- | --- |
| Files | `tests/fixtures/synthetic.py`, written under a temporary `data/` path by the tests | Operator-supplied CSVs. Not in this repository. |
| What a pass means | The loader, split, trainer, four conditions, and export code ran | Nothing, until `inspect_dataset.py` is run on those files |
| Dataset name | `train_baseline.py` always stores the name `CICIDS2017` and source `local CSV` | The same script stores that name. The name is not proof of the published archive. Confirm `files` and `content_hash` in the inspect JSON. |
| Metrics | Pipeline checks. Do not quote them as CICIDS2017 | Computed only after a finished run, and stored on that row |
| This review | 135 tests, exit 0 | Not run |

`scripts/train_baseline.py` does not look at the file contents before choosing the name `CICIDS2017`. The API ingest body is the place that can set `name` and `source`. Use the API, or read the inspect report, before treating a row as the published dataset.

## Pre-experiment checklist

Do these in order. Stop when a step fails. Do not fill a missing number from a paper or from the synthetic tests.

1. Place `GeneratedLabelledFlows` CSVs in `data/cicids2017/` under the repository root. That directory is the default `VERITY_DATA_DIR` (`./data`). Use `MachineLearningCSV` only for a baseline that does not retrieve. Retrieval needs source and destination IP.
2. Run `python scripts/inspect_dataset.py --csv data/cicids2017 --seed 42`. Read `split.split_strategy`, `class_counts`, `warnings`, and `files`. For a retrieval experiment, `split_strategy` must be `source_ip_group`. `stratified_row_no_session_key` means the file has no usable source IP on at least half of the rows.
3. Confirm each class has at least three source groups. Fewer than three raises `dataset_invalid` and does not register a dataset.
4. Train once: `python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42`. Leave `--calibration` unset so the fit stays Platt scaling (`sigmoid`). Record `model_id` from the JSON. The artifact is `artifacts/models/<model-id>.joblib`. The frame is `artifacts/datasets/cicids2017/flows.csv`.
5. Run all four conditions with no `--limit` and no `--condition`:

```bash
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test \
  --seed 42
```

6. Export each stored id. Compare the four JSON files. They are one result only when `cohort_sha256`, dataset version, content hash, model version, artifact hash, thresholds, retrieval caps, and temporal window match. A null difference between conditions is a valid outcome.
7. Do not delete a row to replace its metrics. A matching fingerprint is refused. `--allow-repeat` stores a second row. `--limit` is a smoke run and is labeled partial in the stored limitations.

`--seed` on inspect and train is the split seed and the model seed. `--seed` on `run_experiments.py` is the cohort shuffle inside the split that was already stored. Use 42 for all three unless the protocol for that run says otherwise. Changing the experiment seed changes which alerts are included. It does not reassign train, validation, and test.

## The same eligible test split

`ExperimentService.run` takes rows with `frame["split"] == request.split`, sorts their evidence ids, shuffles with the experiment seed, and applies `--limit`. `select_cohort` does not receive the condition. `scripts/run_experiments.py` loops the four conditions with one dataset id, one model id, one split, and one seed. The default split is `test`. `train` is not a choice.

The synthetic test `test_four_conditions_share_a_cohort_and_a_repeat_does_not_overwrite` asserted one shared `cohort_sha256` and the same `cohort_evidence_ids` for `ml_baseline`, `investigation_no_requery`, `investigation_bounded_requery`, and `oracle_retrieval`. That test uses the synthetic CSV. It is evidence that the code path is shared. It is not evidence about CICIDS2017.

An investigation loads the evidence store with `split` set to the alert's split, so a test alert does not retrieve a training flow. The classifier still scores only the alert flow.

Nothing in the script waits until all four rows exist. If the third condition raises, the first two rows remain. Compare conditions only after four exports exist and the fields above match. `oracle_retrieval` is a bound on retrieved context, not on accuracy.

## Verification of the seventeen contracts

Each row is the contract in the current code. "Suite" means the synthetic tests passed. "Real files" means this review did not execute it on CICIDS2017.

### 1. Dataset directory

Documented layout: CSVs under `VERITY_DATA_DIR`, example `data/cicids2017/`. Default data directory is `./data`.

The API resolves `relative_path` inside that directory and rejects `..`, an absolute path, and a CSV symlink that resolves outside it. `scripts/inspect_dataset.py` and `scripts/train_baseline.py` take `--csv` as a filesystem path. They do not call that API check. A CSV symlink is still rejected when its target leaves the directory given to `--csv`.

Status: contract matches `docs/dataset.md` and `README.md`. Real files: not present.

### 2. CICFlowMeter CSV format

Two packages are accepted:

- GeneratedLabelledFlows: Flow ID, Source IP, Source Port, Destination IP, Destination Port, Protocol, Timestamp, statistics, Label.
- MachineLearningCSV: statistics and Label, typically from Destination Port. A missing IP column adds a warning and the split is not session-aware.

Files must be UTF-8. A directory load sorts `*.csv` recursively. An empty file, a missing header, a header with an empty name, or a non-CSV suffix is `dataset_invalid`.

Status: implemented in `app/data/loaders/cicids2017.py` and `app/data/validation/schema.py`. Real files: not loaded.

### 3. Required columns

`Label` is required. At least one name from `KNOWN_NUMERIC_FEATURES` in `app/core/constants.py` must be present. That list is the CICFlowMeter numeric fields, including `destination_port` and `protocol`. Identity columns are optional for a baseline and required, in practice, for retrieval: `flow_id`, `source_ip`, `source_port`, `destination_ip`, `timestamp`.

Status: a frame with no label, or with no known numeric feature, raises `DatasetValidationError`. Covered by the suite. Real files: not loaded.

### 4. Supported labels

After whitespace, non-breaking space, and dash normalization, the text `benign` becomes `BENIGN`. Every other non-empty label becomes `MALICIOUS`. The original string is stored as `label_original` and is not a model input.

Recognized attack names, after that normalization, are: `ftp-patator`, `ssh-patator`, `dos hulk`, `dos goldeneye`, `dos slowloris`, `dos slowhttptest`, `heartbleed`, `web attack - brute force`, `web attack - xss`, `web attack - sql injection`, `infiltration`, `bot`, `portscan`, `ddos`. Any other non-benign string is still `MALICIOUS` and is listed in `unrecognized_labels` and in the warnings.

Blank labels, and the text `nan` or `<na>`, are dropped. They are not given a guessed class.

Status: `normalize_label` and `test_benign_and_web_attack_labels`. Real files: not loaded.

### 5. Duplicate headers

Names are stripped, lowercased, and turned into snake case before duplicates are resolved. `Flow Bytes/s` becomes `flow_bytes_s`. A repeated normalized name keeps the first column. Later copies are renamed with `__dup` and dropped. The known second header `Fwd Header Length.1` normalizes to `fwd_header_length_1`, is listed in `DROPPED_DUPLICATE_COLUMNS`, and is dropped. The warning names the dropped columns.

Status: `dedupe_column_names` and `test_column_normalization_matches_cicflowmeter_names`. Real files: not loaded.

### 6. CWE spelling

`CWR Flag Count` normalizes to `cwr_flag_count` and is aliased to `cwe_flag_count`. `CWE Flag Count` is already `cwe_flag_count`. If both spellings are in one file, both names collapse to `cwe_flag_count` and the duplicate-header rule keeps the first.

Status: alias in `COLUMN_ALIASES` and the unit assertion `normalize_column_name("CWR Flag Count") == "cwe_flag_count"`. Real files: not loaded.

### 7. Missing values

Infinite values, including the text `inf`, become missing and are counted. A non-numeric feature cell becomes missing and is counted. A row whose features are all missing is dropped. Median imputation is not done at ingest. `SimpleImputer(strategy="median")` is fit on the training split only, inside the saved pipeline. A non-finite value at prediction time is imputed with that training median.

Status: `clean_frame` and `test_imputer_median_comes_from_training_rows_only`. Real files: not loaded.

### 8. Feature selection

The candidate list is the known numeric names that are present, in the order of `KNOWN_NUMERIC_FEATURES`. Unexpected columns are named in metadata and dropped. They are not features and they are not evidence fields. Constant columns are dropped using the training split only. Identifiers and labels are refused if they are passed as features.

`destination_port` and `protocol` stay. Destination port can stand in for a service used by an attack script. That limitation is stored on the model.

Status: `validate_columns`, `_ordered_features`, `_informative_features`. Suite covers the refusal and the training-only constant drop. Real files: the kept feature list will depend on which columns vary in that export.

### 9. Leakage prevention

Excluded from the matrix: flow id, source IP, destination IP, source port, timestamp, label, and original label. The label is used to stratify source-IP groups and to fit the model on the training rows. It is not a retrieval input. Ground truth is joined onto an experiment case only after the controller returns. The evidence payload schema rejects a label field.

The imputer, scaler, and logistic regression are fit on training rows. The calibrator is fit on validation `decision_function` scores. Test rows are scored after that freeze. The scaler's `n_samples_seen_` must equal the training row count.

Status: suite, including `test_identifiers_and_labels_cannot_be_trained` and `test_preprocessing_and_calibration_ignore_the_test_split`. Destination hosts can still appear in more than one split. That limit is written into dataset metadata. It is not removed by this checklist.

### 10. Source-IP-aware splitting

When at least half of the rows have a usable source IP, the strategy is `source_ip_group`. Every flow from that IP goes to one split. Groups are stratified by whether the group contains any `MALICIOUS` flow. Each class needs at least three groups. Default fractions are 0.70 train, 0.15 validation, 0.15 test. The seed is stored. `SPLIT_ALGORITHM_VERSION` is 1.

Below the half-row threshold, the strategy is `stratified_row_no_session_key`. Do not describe those metrics as session-aware, and do not run a retrieval comparison on that split.

Status: `assign_dataset_splits` and `test_prepare_is_reproducible_and_does_not_leak_groups`. Real CICIDS group counts: not computed.

### 11. Calibration requirements

Default is Platt scaling: `sigmoid`, a logistic map from validation decision scores. Isotonic regression is optional and is not the default. It is refused, with `calibration_failed`, unless the validation split has at least 20 rows and at least 5 rows of each class. It does not fall back to Platt. Both methods require two classes in the training split and two classes in the validation split.

`raw_scores` are the base `predict_proba`. They are not the investigation band. `calibrated_confidence` is the calibrated probability of the predicted class. With no calibrator, investigation conditions return `NEEDS_REVIEW` and reason `uncalibrated_score`.

A real comparison of isotonic regression against Platt scaling on CICIDS2017 was not run. Do not rank them from the synthetic tests.

### 12. Model training commands

```bash
python scripts/inspect_dataset.py --csv data/cicids2017 --seed 42
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42
python scripts/evaluate_baseline.py --model-id <model-id> --split test
```

HTTP, after the files are under `VERITY_DATA_DIR`:

```bash
curl -s -X POST http://127.0.0.1:8741/api/v1/datasets/cicids2017/ingest \
  -H 'Content-Type: application/json' \
  -d '{"relative_path":"cicids2017","name":"CICIDS2017","seed":42}'
```

Then `POST /api/v1/models/train` with `{"dataset_id":"cicids2017","name":"logistic_baseline","seed":42,"calibration":"sigmoid"}`.

Training is synchronous. The test metrics in the response are the score of that frozen model. They are not a published result, and they were not used to choose a penalty or `C`. There is no hyperparameter search.

`inspect_dataset.py` prints `DatasetValidationError` as JSON and exits 1. `train_baseline.py` does not catch that error. A bad file there is a traceback whose message is the same `dataset_invalid` text.

### 13. Model artifact locations

| Object | Path |
| --- | --- |
| SQLite database, default | `artifacts/verity.db` |
| Prepared frame | `artifacts/datasets/<dataset-id>/flows.csv` plus `metadata.json` with `frame_sha256` |
| Model | `artifacts/models/<model-id>.joblib` |

The joblib payload is a dict with the pipeline and metadata. Load checks schema version, feature order, a fitted calibrator, method agreement, and the stored SHA-256 when the caller has it. A mismatch is HTTP 409 `model_not_ready` and does not start an investigation row. The frame loader refuses a pickle name and a pickle payload prefix.

These paths are relative to `VERITY_ARTIFACT_DIR` (`./artifacts` by default).

### 14. Experiment execution commands

```bash
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test \
  --seed 42
```

Omit `--condition` to run, in order: `ml_baseline`, `investigation_no_requery`, `investigation_bounded_requery`, `oracle_retrieval`. `--split` accepts `test` or `validation`. A validation run is for debugging. Do not report it as the held-out result.

### 15. Output locations

The four runs are rows in the `experiments` table. The script prints their JSON to stdout. That print is not the archive.

Export without modifying the row:

```bash
python scripts/export_experiment.py --experiment-id <experiment-id> --output experiments/<experiment-id>.json
```

The export format is `verity.experiment`, format version 1. The note on the file says a synthetic fixture is not a CICIDS2017 result. Omit `--output` to write the same JSON to stdout. Case lines include provenance and do not copy addresses or feature values. Addresses remain on the investigation row.

`GET /api/v1/experiments` omits the case log. `GET /api/v1/experiments/{id}` includes it, with `ground_truth_joined_after_investigation` true.

### 16. Reproducibility settings

Record these from the stored config before comparing two conditions:

- dataset id, dataset version, content hash
- split name, `split_algorithm_version`, split seed, split counts
- experiment seed, model seed
- model id, model version, calibration method, artifact SHA-256
- `finalize_confidence` 0.85, `review_confidence` 0.55, re-query cap 2
- `max_evidence_per_action` 50, `oracle_max_evidence` 200, `temporal_window_seconds` 300
- explanation provider (`template` unless the environment says otherwise)
- Python, NumPy, and scikit-learn versions
- `cohort_sha256` and the ordered cohort ids

The fingerprint includes the condition, so the four rows are different fingerprints and can all be stored. It also includes the retrieval caps, the temporal window, the calibration method, the artifact hash, and the runtime versions. Changing one of those inserts a new row. It does not edit the old row.

NumPy's Generator has no separate version from NumPy. A future NumPy release can reshuffle a cohort for the same integer seed. The stored runtime version is what makes that visible. This review did not re-run a cohort under a second NumPy version.

No confidence interval, bootstrap, or significance test is implemented. Alerts that share a source IP are not independent. Do not add a test, and do not describe the point estimates as a significance result.

### 17. Invalid dataset files

These are `DatasetValidationError`, code `dataset_invalid`, HTTP 400 on the ingest route. The message is the one in the table. The suite covers the empty file, the header-only file, the missing label, the path escape, the byte cap, the row cap, and the symlink that leaves the data directory.

| Condition | Message starts with |
| --- | --- |
| Path missing, or not under the API data directory | `Dataset path does not exist` or `Dataset path must stay inside` |
| Directory with no CSV | `No CSV files found` |
| Symlink outside the dataset directory | `A CSV path resolved outside` |
| Not UTF-8 | `is not UTF-8` |
| Empty file or no header | `is empty` or `has no header` |
| Empty column name | `has an empty column name` |
| Header and no data rows | `has a header and no data rows` |
| Every data row has the wrong field count | `has no usable data rows` |
| Unreadable CSV | `could not be parsed as CSV` |
| No `Label` column | `The file has no Label column` |
| No known numeric feature | `None of the known CICFlowMeter numeric features` |
| No rows left after cleaning | `No rows remained after cleaning` |
| Fewer than three groups in a class | `At least 3 are required` |
| Over the byte cap, including a read past `stat` | `exceed the configured limit` |
| Over the row cap | `exceeds the configured row limit` |
| Duplicate dataset id | HTTP 409 `conflict`, not `dataset_invalid` |

Rows with a field count that does not match the header are skipped and counted. They do not fail the file by themselves when other rows parse. That count is `corrupt_rows_skipped` and a warning.

A file that is a well-formed CICFlowMeter-shaped CSV but is not the published CICIDS2017 archive still ingests. The metadata records the hashes of the files that were read. Do not describe that run as CICIDS2017 because the loader succeeded.

## Not ready, and not claimed

- The published CSVs are not on disk. No real experiment was started.
- Docker was not part of this check. The last audit left the image unbuilt.
- The pytest suite uses SQLite. This review did not point it at PostgreSQL.
- There is no authentication. The service is a local research process.
- The template explanation provider is the default. A fidelity gap from that provider checks the perturbation code. It is not an evaluation of a language model.
- `llm_cost` stays null.
