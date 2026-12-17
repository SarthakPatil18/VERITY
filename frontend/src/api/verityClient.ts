export interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
  };
}

export class VerityApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'VerityApiError';
    this.status = status;
    this.code = code;
  }
}

export interface HealthResponse {
  status: string;
  version: string;
  database?: string;
}

export interface ApiDataset {
  dataset_id: string;
  name: string;
  version: string;
  source: string;
  status: string;
  content_hash: string;
  split_strategy: string;
  created_at: string;
  updated_at: string;
  metadata: Record<string, unknown>;
}

export interface ApiModel {
  model_id: string;
  name: string;
  version: string;
  dataset_id: string;
  dataset_version: string;
  algorithm: string;
  calibration_method: string;
  artifact_sha256: string;
  feature_names: string[];
  split_strategy: string;
  limitations: string[];
  metrics: Record<string, unknown>;
  created_at: string;
}

export interface ApiEvidenceRecord {
  evidence_id: string;
  source_file: string;
  source_row: number;
  timestamp: string | null;
  retrieval_round: number;
  retrieval_action: string;
  retrieval_reason: string;
  relationship: string;
  source_ip?: string | null;
  destination_ip?: string | null;
  source_port?: number | null;
  destination_port?: number | null;
  protocol?: number | null;
  features?: Record<string, number | null>;
}

export interface ApiHistoryEvent {
  state: string;
  at: string;
  detail: Record<string, unknown>;
}

export interface ApiExplanation {
  summary: string;
  influential_features?: string[];
  evidence_references?: string[];
  limitations?: string[];
  provider?: string;
}

export interface ApiInvestigationRecord {
  investigation_id: string;
  alert_id: string;
  status: string;
  condition: string;
  model_id: string | null;
  model_name: string | null;
  model_version: string | null;
  dataset_id: string | null;
  dataset_version: string | null;
  verdict: 'BENIGN' | 'MALICIOUS' | 'NEEDS_REVIEW' | null;
  predicted_label: 'BENIGN' | 'MALICIOUS' | null;
  raw_scores: Record<string, number> | null;
  calibrated_confidence: number | null;
  calibrated_probabilities: Record<string, number> | null;
  is_calibrated: boolean | null;
  evidence: ApiEvidenceRecord[];
  evidence_ids: string[];
  retrieval_actions: string[];
  history: ApiHistoryEvent[];
  requery_rounds: number;
  retrieval_operations: number;
  retrieval_failures: number;
  decision_reason: string | null;
  started_at: string;
  ended_at: string | null;
  duration_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  explanation: ApiExplanation | null;
  explanation_error: string | null;
  explanation_provider: string | null;
}

export interface ApiExperiment {
  experiment_id: string;
  name: string;
  status: string;
  condition: string;
  dataset_id: string;
  dataset_version: string | null;
  model_id: string;
  model_version: string | null;
  seed: number;
  config: Record<string, unknown>;
  metrics: Record<string, unknown> | null;
  limitations: string[];
  investigation_ids: string[];
  error: string | null;
  started_at: string;
  ended_at: string | null;
}

export interface ApiMetricsResponse {
  definitions: Record<string, string>;
  experiment_id: string | null;
  metrics: Record<string, unknown> | null;
  limitations: string[];
}

export interface ApiMcNemarSummary {
  n_pairs: number;
  n_a_only: number;
  n_b_only: number;
  accuracy_a: number | null;
  accuracy_b: number | null;
  accuracy_diff: number | null;
  p_value: number | null;
}

export interface ApiBootstrapCI {
  mean_diff: number | null;
  ci_low: number | null;
  ci_high: number | null;
}

export interface ApiExperimentCompareResponse {
  baseline_experiment_id: string;
  candidate_experiment_id: string;
  condition_a: string | null;
  condition_b: string | null;
  cohort_sha256: string | null;
  n_paired: number;
  n_bootstrap: number;
  seed: number;
  mcnemar_strict_accuracy: ApiMcNemarSummary;
  mcnemar_both_finalized_accuracy: ApiMcNemarSummary;
  paired_bootstrap: {
    strict_accuracy_diff: ApiBootstrapCI;
    needs_review_rate_diff: ApiBootstrapCI;
    mean_latency_ms_diff: ApiBootstrapCI;
  };
  limitations: string[];
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '');

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  const text = await response.text();
  const parsed = text ? (JSON.parse(text) as unknown) : null;
  if (!response.ok) {
    const err = parsed as ApiErrorPayload | null;
    throw new VerityApiError(
      response.status,
      err?.error?.code || `http_${response.status}`,
      err?.error?.message || `Request failed with status ${response.status}`,
    );
  }
  return parsed as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/health');
}

export async function fetchDatasets(limit = 50): Promise<{ items: ApiDataset[]; total: number }> {
  return requestJson<{ items: ApiDataset[]; total: number }>(`/datasets?limit=${limit}&offset=0`);
}

export async function fetchModels(limit = 50): Promise<{ items: ApiModel[]; total: number }> {
  return requestJson<{ items: ApiModel[]; total: number }>(`/models?limit=${limit}&offset=0`);
}

export async function fetchExperiments(
  limit = 50,
): Promise<{ items: ApiExperiment[]; total: number }> {
  return requestJson<{ items: ApiExperiment[]; total: number }>(
    `/experiments?limit=${limit}&offset=0`,
  );
}

export async function fetchExperiment(experimentId: string): Promise<ApiExperiment> {
  return requestJson<ApiExperiment>(`/experiments/${encodeURIComponent(experimentId)}`);
}

export async function fetchMetrics(experimentId?: string): Promise<ApiMetricsResponse> {
  const query = experimentId ? `?experiment_id=${encodeURIComponent(experimentId)}` : '';
  return requestJson<ApiMetricsResponse>(`/metrics${query}`);
}

export async function createAlert(payload: {
  dataset_id?: string;
  evidence_id?: string;
  features?: Record<string, number | null>;
  source_ip?: string | null;
  destination_ip?: string | null;
  source_port?: number | null;
  destination_port?: number | null;
  protocol?: number | null;
  timestamp?: string | null;
}): Promise<{ alert_id: string }> {
  return requestJson<{ alert_id: string }>('/alerts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function runInvestigation(payload: {
  alert_id: string;
  model_id: string;
  condition: string;
  generate_explanation?: boolean;
}): Promise<ApiInvestigationRecord> {
  return requestJson<ApiInvestigationRecord>('/investigations', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function ingestDataset(
  datasetId: string,
  payload: {
    relative_path: string;
    name?: string;
    source?: string;
    version?: string | null;
    seed?: number;
  },
): Promise<ApiDataset> {
  return requestJson<ApiDataset>(`/datasets/${encodeURIComponent(datasetId)}/ingest`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function trainModel(payload: {
  dataset_id: string;
  name?: string;
  seed?: number;
  calibration?: 'sigmoid' | 'isotonic';
}): Promise<ApiModel> {
  return requestJson<ApiModel>('/models/train', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function createExperiment(payload: {
  name: string;
  dataset_id: string;
  model_id: string;
  condition:
    | 'ml_baseline'
    | 'investigation_no_requery'
    | 'investigation_bounded_requery'
    | 'oracle_retrieval';
  seed?: number;
  split?: 'test' | 'validation';
  limit?: number | null;
  generate_explanation?: boolean;
  faithfulness_sample_size?: number;
  allow_repeat?: boolean;
}): Promise<ApiExperiment> {
  return requestJson<ApiExperiment>('/experiments', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function compareExperiments(payload: {
  baseline_experiment_id: string;
  candidate_experiment_id: string;
  n_bootstrap?: number;
  seed?: number;
}): Promise<ApiExperimentCompareResponse> {
  return requestJson<ApiExperimentCompareResponse>('/experiments/compare', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
