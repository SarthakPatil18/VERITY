"""Research controls and dataset contracts.

Values here are part of the experimental definition. Changing a threshold,
the re-query cap, or the fidelity-gap formula changes what a result means
and must be recorded in the experiment configuration and an ADR.
"""

from __future__ import annotations

APP_VERSION = "0.1.0"
ARTIFACT_SCHEMA_VERSION = 1
SPLIT_ALGORITHM_VERSION = 1

# The controller enforces this cap even if a caller asks for more.
ABSOLUTE_MAX_REQUERY_ROUNDS = 2

# Ingest ceilings. Settings cannot raise these. The byte cap is also enforced
# by reading the file, not only by stat. The row cap stops a small CSV of
# many short rows from expanding into an unbounded frame. Five million rows
# is above the published CICIDS2017 flow count.
ABSOLUTE_MAX_DATASET_BYTES = 2_000_000_000
ABSOLUTE_MAX_DATASET_ROWS = 5_000_000

BENIGN_LABEL = "BENIGN"
MALICIOUS_LABEL = "MALICIOUS"
NEEDS_REVIEW_LABEL = "NEEDS_REVIEW"
CLASS_LABELS = {0: BENIGN_LABEL, 1: MALICIOUS_LABEL}

# Keys that must never enter a model matrix or a re-query decision.
FORBIDDEN_FEATURE_KEYS = frozenset(
    {
        "label",
        "label_original",
        "label_binary",
        "ground_truth",
        "groundtruth",
        "attack",
        "attack_type",
        "target",
        "y",
    }
)

# Published CICIDS2017 attack names after label normalization.
# Unknown non-benign labels are still treated as malicious and reported.
KNOWN_ATTACK_LABELS = frozenset(
    {
        "ftp-patator",
        "ssh-patator",
        "dos hulk",
        "dos goldeneye",
        "dos slowloris",
        "dos slowhttptest",
        "heartbleed",
        "web attack - brute force",
        "web attack - xss",
        "web attack - sql injection",
        "infiltration",
        "bot",
        "portscan",
        "ddos",
    }
)

IDENTIFIER_COLUMNS = frozenset(
    {
        "flow_id",
        "source_ip",
        "source_port",
        "destination_ip",
        "timestamp",
    }
)

# Second copy of Fwd Header Length emitted by CICFlowMeter.
DROPPED_DUPLICATE_COLUMNS = frozenset({"fwd_header_length_1"})

# Numeric CICFlowMeter fields that may be used as model features.
# Destination port and protocol describe the flow. Source IP, destination IP,
# source port, flow id, and timestamp are identifiers and are excluded.
KNOWN_NUMERIC_FEATURES = (
    "destination_port",
    "protocol",
    "flow_duration",
    "total_fwd_packets",
    "total_backward_packets",
    "total_length_of_fwd_packets",
    "total_length_of_bwd_packets",
    "fwd_packet_length_max",
    "fwd_packet_length_min",
    "fwd_packet_length_mean",
    "fwd_packet_length_std",
    "bwd_packet_length_max",
    "bwd_packet_length_min",
    "bwd_packet_length_mean",
    "bwd_packet_length_std",
    "flow_bytes_s",
    "flow_packets_s",
    "flow_iat_mean",
    "flow_iat_std",
    "flow_iat_max",
    "flow_iat_min",
    "fwd_iat_total",
    "fwd_iat_mean",
    "fwd_iat_std",
    "fwd_iat_max",
    "fwd_iat_min",
    "bwd_iat_total",
    "bwd_iat_mean",
    "bwd_iat_std",
    "bwd_iat_max",
    "bwd_iat_min",
    "fwd_psh_flags",
    "bwd_psh_flags",
    "fwd_urg_flags",
    "bwd_urg_flags",
    "fwd_header_length",
    "bwd_header_length",
    "fwd_packets_s",
    "bwd_packets_s",
    "min_packet_length",
    "max_packet_length",
    "packet_length_mean",
    "packet_length_std",
    "packet_length_variance",
    "fin_flag_count",
    "syn_flag_count",
    "rst_flag_count",
    "psh_flag_count",
    "ack_flag_count",
    "urg_flag_count",
    "cwe_flag_count",
    "ece_flag_count",
    "down_up_ratio",
    "average_packet_size",
    "avg_fwd_segment_size",
    "avg_bwd_segment_size",
    "fwd_avg_bytes_bulk",
    "fwd_avg_packets_bulk",
    "fwd_avg_bulk_rate",
    "bwd_avg_bytes_bulk",
    "bwd_avg_packets_bulk",
    "bwd_avg_bulk_rate",
    "subflow_fwd_packets",
    "subflow_fwd_bytes",
    "subflow_bwd_packets",
    "subflow_bwd_bytes",
    "init_win_bytes_forward",
    "init_win_bytes_backward",
    "act_data_pkt_fwd",
    "min_seg_size_forward",
    "active_mean",
    "active_std",
    "active_max",
    "active_min",
    "idle_mean",
    "idle_std",
    "idle_max",
    "idle_min",
)

COLUMN_ALIASES = {
    "src_ip": "source_ip",
    "dst_ip": "destination_ip",
    "dest_ip": "destination_ip",
    "src_port": "source_port",
    "dst_port": "destination_port",
    "dest_port": "destination_port",
    # The published CSV spells the CWR flag as CWE. Accept the corrected name.
    "cwr_flag_count": "cwe_flag_count",
}

TIMESTAMP_FORMATS = (
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %I:%M:%S %p",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %I:%M %p",
    "%m/%d/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)

# Project-specific fidelity gap. See docs/decisions/0005-fidelity-gap.md.
FIDELITY_GAP_FORMULA = (
    "FG = CFI - IFI, where IFI is the mean absolute change in calibrated "
    "P(MALICIOUS) when each explanation-cited feature is replaced, one at a "
    "time, by its training-set median, and CFI is the same mean for an equal-sized "
    "control set of non-cited features with the smallest absolute logistic-regression "
    "coefficients. FG < 0 means the cited features move the prediction more than the controls."
)

METRIC_DEFINITIONS = {
    "accuracy": "Fraction of cases whose predicted class equals the ground-truth class.",
    "macro_precision": "Unweighted mean of per-class precision. Labels are BENIGN and MALICIOUS.",
    "macro_recall": "Unweighted mean of per-class recall.",
    "macro_f1": "Unweighted mean of per-class F1.",
    "malicious_precision": "Precision with MALICIOUS as the positive class.",
    "malicious_recall": "Recall with MALICIOUS as the positive class.",
    "false_positive_rate": "False MALICIOUS predictions divided by the number of BENIGN cases.",
    "false_negative_rate": "False BENIGN predictions divided by the number of MALICIOUS cases.",
    "roc_auc_calibrated": "Area under the ROC curve using calibrated P(MALICIOUS), when both classes are present.",
    "pr_auc_calibrated": "Average precision (PR-AUC) using calibrated P(MALICIOUS), when both classes are present.",
    "brier_score_calibrated": "Mean squared error of calibrated P(MALICIOUS). Lower is better.",
    "per_class": (
        "Precision, recall, F1, and support for BENIGN and for MALICIOUS. "
        "Macro averages are the unweighted mean of the two classes."
    ),
    "brier_score_uncalibrated": (
        "Mean squared error of the base classifier's predict_proba for MALICIOUS. "
        "This is not a calibrated probability."
    ),
    "expected_calibration_error": (
        "Count-weighted mean absolute gap between bin confidence and the observed "
        "MALICIOUS fraction. Bins are equal-width on [0, 1]. Empty bins are omitted. "
        "This is a diagnostic, not a published CICIDS2017 result."
    ),
    "referral_rate": "Fraction of investigations whose verdict is NEEDS_REVIEW.",
    "strict_accuracy": (
        "Fraction of cases whose verdict equals the ground-truth class. "
        "NEEDS_REVIEW never matches and is counted incorrect."
    ),
    "p95_latency_ms": "95th percentile of per-investigation duration in milliseconds.",
    "explanation_latency_ms": (
        "Total time spent generating explanations in milliseconds, tracked separately from retrieval."
    ),
    "fidelity_gap": FIDELITY_GAP_FORMULA,
}
