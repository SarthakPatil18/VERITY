# 0006 — Local research, not a hardened service

The API does not authenticate callers. Anyone who can reach the port can ingest a dataset the server is allowed to read, train, and run investigations. Bind it to localhost and do not expose it as a production triage service.

Protections that do exist: environment-based secrets, path confinement for API dataset reads, file-size limit, rejection of ground-truth keys on alerts, separation of the ground-truth table from prediction code, a hard re-query cap, timeouts and schema checks for the optional language-model call, sanitizing of evidence text before it is placed in a prompt, redaction of common API-key patterns in logs, and rejection of cross-site state-changing requests that send `Sec-Fetch-Site`.

Uploads are not accepted. An operator puts CSVs in `VERITY_DATA_DIR` or passes a path to a local script.
