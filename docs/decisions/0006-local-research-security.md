# 0006 — Local research, not a hardened service

The API does not authenticate callers. Anyone who can reach the port can ingest a dataset the server is allowed to read, train, and run investigations. Bind it to localhost and do not expose it as a production triage service.

Protections that do exist: environment-based secrets, path confinement for API dataset reads, rejection of a CSV symlink that resolves outside the data directory, a dataset file-size limit, a request-body limit, bounded list pages, rejection of ground-truth keys on alerts, separation of the ground-truth table from prediction code, a hard re-query cap, timeouts and schema checks for the optional language-model call, sanitizing of evidence text before it is placed in a prompt, redaction of common API-key and database-URL patterns in log lines and tracebacks, and rejection of cross-site state-changing requests that send `Sec-Fetch-Site`.

Uploads are not accepted. An operator puts CSVs in `VERITY_DATA_DIR` or passes a path to a local script. Error responses use `{"error": {"code", "message"}}` and do not include a stack trace. Ground-truth labels appear on the experiment case log after the investigation returns. They are not on alert or investigation responses. This process still does not authenticate callers.
