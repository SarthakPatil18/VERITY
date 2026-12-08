# 0010 — Ingestion faults and fit boundaries stay explicit

The logistic baseline is unchanged. The pipeline around it now refuses a few silent paths.

A CSV row that does not have the header's field count is skipped and counted. An empty file and a header-only file are rejected. Duplicate headers keep the first column. `CWR Flag Count` still aliases the published `CWE` spelling, and a second copy of that column is dropped. Cells that are not numeric, and infinite values, become missing values and are counted. Unexpected columns are recorded and removed so they cannot become features later.

Labels and IP addresses are rejected if a caller puts them in the feature list. Constant columns are chosen from the training split only. The scaler records its fit size, and that size must equal the training split. The calibrator is fit on validation decision scores, uses the training seed, and records the validation row count. Test labels are not an input to either fit.

A loaded artifact must carry the schema version, the same feature order as the pipeline, a fitted calibrator, and no identifier or label feature. When the database has a digest, the file hash has to match it. Evaluation adds per-class precision and F1, and an expected calibration error computed from the reliability bins. Those fields describe a scored split. They are not a substitute for a CICIDS2017 run.
