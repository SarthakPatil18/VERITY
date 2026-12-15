export type NavPage =
  | 'overview'
  | 'queue'
  | 'investigation'
  | 'evidence'
  | 'workflow'
  | 'analytics'
  | 'reports'
  | 'settings';

export type DatasetEnv = 'CICIDS2017' | 'LANL' | 'CICIDS2017 + LANL';

export type Severity = 'Critical' | 'High' | 'Medium' | 'Low';

export type InvestigationStatus =
  | 'Pending'
  | 'Investigating'
  | 'Re-querying'
  | 'FINALIZE'
  | 'NEEDS_REVIEW';

export type ClassifierLabel = 'MALICIOUS' | 'BENIGN';

export type ConfidenceBand = 'high' | 'borderline' | 'low' | 'uncalibrated';

export type RetrievalAction =
  | 'initial_alert_flow'
  | 'same_source_ip'
  | 'same_destination_ip'
  | 'same_conversation'
  | 'temporal_neighborhood';

export interface EvidenceItem {
  id: string;
  sourceFile: string;
  sourceRow: number;
  timestamp: string;
  round: number;
  action: RetrievalAction;
  reason: string;
  relationship: string;
  sourceIp: string;
  destinationIp: string;
  sourcePort: number;
  destinationPort: number;
  protocol: string;
  features: Record<string, number | string>;
}

export interface FeatureContribution {
  feature: string;
  value: number | string;
  contribution: number;
}

export interface RequeryEvent {
  round: number;
  reason: string;
  requestedAction: RetrievalAction;
  additionalEvidenceCount: number;
  retrievedIds: string[];
  updatedConfidence: number;
  statusAfterRound: string;
}

export interface TimelineStage {
  id: 'retrieval' | 'pattern_matching' | 'reasoning' | 'explanation';
  name: string;
  status: 'idle' | 'running' | 'completed' | 'skipped';
  description: string;
  inputSummary: string;
  outputSummary: string;
  timestamp: string;
  order: number;
  isReadOnly?: boolean;
}

export interface AlertRecord {
  id: string;
  dataset: 'CICIDS2017' | 'LANL';
  eventType: string;
  sourceEntity: string;
  destinationEntity: string;
  sourcePort: number;
  destinationPort: number;
  protocol: string;
  severity: Severity;
  rawScore: number;
  calibratedConfidence: number | null;
  predictedLabel: ClassifierLabel;
  band: ConfidenceBand;
  investigationStatus: InvestigationStatus;
  timestamp: string;
  isPrimaryCase?: boolean;
  inputFeatures: Record<string, number | string>;
  initialEvidenceSummary: string;
  initialEvidence: EvidenceItem[];
  requeryPoolRound1?: EvidenceItem[];
  requeryPoolRound2?: EvidenceItem[];
  topContributions: FeatureContribution[];
  explanationText: string;
  supportingEvidenceIds: string[];
  limitations: string[];
}

export interface InvestigationRunState {
  alertId: string;
  status: InvestigationStatus;
  currentRound: number;
  maxRounds: number;
  evidenceCollected: EvidenceItem[];
  requeryHistory: RequeryEvent[];
  stages: TimelineStage[];
  finalLabel: ClassifierLabel;
  calibratedConfidence: number | null;
  uncertaintyTriggered: boolean;
  uncertaintyReason: string;
  explanationGenerated: boolean;
  explanationText: string;
  supportingEvidenceIds: string[];
}

export interface VeritySettings {
  datasetEnv: DatasetEnv;
  modelName: string;
  classificationThreshold: number;
  uncertaintyDelta: number;
  maxRequeryRounds: number;
  explanationProvider: 'template' | 'openai_compatible';
  researchCondition:
    | 'ml_baseline'
    | 'investigation_no_requery'
    | 'investigation_bounded_requery'
    | 'oracle_retrieval';
}

export interface GlobeNode {
  id: string;
  name: string;
  region: string;
  lat: number;
  lon: number;
  dataset: string;
  role: string;
  status: string;
  activeAlerts: number;
  description: string;
  targetPage: NavPage;
}
