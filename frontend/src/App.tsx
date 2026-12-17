import { useCallback, useEffect, useState } from 'react';
import { LoadingScreen } from './components/LoadingScreen';
import { LandingPage } from './components/LandingPage';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { OverviewPage } from './pages/OverviewPage';
import { AlertQueuePage } from './pages/AlertQueuePage';
import { InvestigationPage } from './pages/InvestigationPage';
import { EvidenceExplorerPage } from './pages/EvidenceExplorerPage';
import { AgentWorkflowPage } from './pages/AgentWorkflowPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';
import {
  createAlert,
  fetchDatasets,
  fetchExperiments,
  fetchHealth,
  fetchModels,
  runInvestigation,
  type ApiDataset,
  type ApiExperiment,
  type ApiInvestigationRecord,
  type ApiModel,
  type HealthResponse,
} from './api/verityClient';
import { DEFAULT_SETTINGS, SAMPLE_ALERTS } from './data/sampleData';
import type {
  AlertRecord,
  EvidenceItem,
  InvestigationRunState,
  NavPage,
  RetrievalAction,
  RequeryEvent,
  TimelineStage,
  VeritySettings,
} from './types/verity';

function buildInitialRun(alert: AlertRecord, maxRounds: number): InvestigationRunState {
  const isAlreadyDone = alert.investigationStatus !== 'Pending';
  const stages: TimelineStage[] = [
    {
      id: 'retrieval',
      name: 'Retrieval Agent',
      status: isAlreadyDone ? 'completed' : 'idle',
      description: 'Collects initial alert flow and bounded relationship records.',
      inputSummary: `Alert ${alert.id}`,
      outputSummary: `${alert.initialEvidence.length} initial record(s)`,
      timestamp: alert.timestamp,
      order: 1,
    },
    {
      id: 'pattern_matching',
      name: 'Pattern-Matching Agent',
      status: isAlreadyDone ? 'completed' : 'idle',
      description: 'Evaluates alert flow using calibrated logistic regression.',
      inputSummary: `${Object.keys(alert.inputFeatures).length} flow features`,
      outputSummary: `${alert.predictedLabel} (${
        alert.calibratedConfidence !== null
          ? alert.calibratedConfidence.toFixed(2)
          : 'Uncalibrated'
      })`,
      timestamp: alert.timestamp,
      order: 2,
    },
    {
      id: 'reasoning',
      name: 'Reasoning & Confidence Agent',
      status: isAlreadyDone ? 'completed' : 'idle',
      description: 'Applies stopping policy and checks uncertainty band.',
      inputSummary: `Band: ${alert.band}`,
      outputSummary: isAlreadyDone ? alert.investigationStatus : 'Awaiting run',
      timestamp: alert.timestamp,
      order: 3,
    },
    {
      id: 'explanation',
      name: 'Explanation Agent',
      status: isAlreadyDone ? 'completed' : 'idle',
      description: 'Generates read-only explanation from saved verdict and evidence.',
      inputSummary: 'Saved verdict + contributions',
      outputSummary: isAlreadyDone ? 'Explanation generated' : 'Pending verdict',
      timestamp: alert.timestamp,
      order: 4,
      isReadOnly: true,
    },
  ];

  return {
    alertId: alert.id,
    status: alert.investigationStatus,
    currentRound: 0,
    maxRounds,
    evidenceCollected: [...alert.initialEvidence],
    requeryHistory: [],
    stages,
    finalLabel: alert.predictedLabel,
    calibratedConfidence: alert.calibratedConfidence,
    uncertaintyTriggered: false,
    uncertaintyReason: 'Not evaluated yet',
    explanationGenerated: isAlreadyDone,
    explanationText: alert.explanationText,
    supportingEvidenceIds: [...alert.supportingEvidenceIds],
  };
}

function buildAllInitialRuns(maxRounds: number): Record<string, InvestigationRunState> {
  const map: Record<string, InvestigationRunState> = {};
  SAMPLE_ALERTS.forEach((a) => {
    map[a.id] = buildInitialRun(a, maxRounds);
  });
  return map;
}

export function App() {
  const [loadingDone, setLoadingDone] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [view, setView] = useState<'landing' | 'workspace'>('landing');
  const [activePage, setActivePage] = useState<NavPage>('overview');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [settings, setSettings] = useState<VeritySettings>(DEFAULT_SETTINGS);
  const [backendConnected, setBackendConnected] = useState(false);
  const [backendHealth, setBackendHealth] = useState<HealthResponse | null>(null);
  const [backendDatasets, setBackendDatasets] = useState<ApiDataset[]>([]);
  const [backendModels, setBackendModels] = useState<ApiModel[]>([]);
  const [backendExperiments, setBackendExperiments] = useState<ApiExperiment[]>([]);
  const [selectedModelId, setSelectedModelId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [queueFilter, setQueueFilter] = useState<{
    severity?: string;
    status?: string;
  }>({});
  const [selectedAlertId, setSelectedAlertId] = useState<string>(SAMPLE_ALERTS[0].id);
  const [runs, setRuns] = useState<Record<string, InvestigationRunState>>(() =>
    buildAllInitialRuns(DEFAULT_SETTINGS.maxRequeryRounds)
  );
  const [isRunning, setIsRunning] = useState(false);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'light') {
      root.classList.add('light');
      root.classList.remove('dark');
    } else {
      root.classList.add('dark');
      root.classList.remove('light');
    }
  }, [theme]);

  const refreshBackend = useCallback(async () => {
    try {
      const health = await fetchHealth();
      setBackendConnected(health.status === 'ok');
      setBackendHealth(health);
      const [datasetsRes, modelsRes, experimentsRes] = await Promise.allSettled([
        fetchDatasets(),
        fetchModels(),
        fetchExperiments(),
      ]);
      if (datasetsRes.status === 'fulfilled') {
        setBackendDatasets(datasetsRes.value.items);
      }
      if (modelsRes.status === 'fulfilled') {
        setBackendModels(modelsRes.value.items);
        if (modelsRes.value.items.length > 0) {
          setSelectedModelId((prev) => prev || modelsRes.value.items[0].model_id);
        }
      }
      if (experimentsRes.status === 'fulfilled') {
        setBackendExperiments(experimentsRes.value.items);
      }
    } catch {
      setBackendConnected(false);
    }
  }, []);

  useEffect(() => {
    void refreshBackend();
  }, [refreshBackend]);

  const selectedAlert =
    SAMPLE_ALERTS.find((a) => a.id === selectedAlertId) || SAMPLE_ALERTS[0];
  const selectedRun = runs[selectedAlert.id];

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  const handleResetSession = useCallback(() => {
    setIsRunning(false);
    setRuns(buildAllInitialRuns(settings.maxRequeryRounds));
    setSelectedAlertId(SAMPLE_ALERTS[0].id);
  }, [settings.maxRequeryRounds]);

  const handleSelectAlert = (alertId: string) => {
    setSelectedAlertId(alertId);
    setActivePage('investigation');
  };

  const handleEnterWorkspace = (page: NavPage = 'overview') => {
    setActivePage(page);
    setView('workspace');
  };

  const handleOpenQueueWithFilter = (filter: {
    severity?: string;
    status?: string;
  }) => {
    setQueueFilter(filter);
    setActivePage('queue');
  };

  const runLocalSimulation = useCallback(
    (alert: AlertRecord, maxRounds: number) => {
      const updateStage = (
        stageId: TimelineStage['id'],
        patch: Partial<TimelineStage>
      ) => {
        setRuns((prev) => {
          const cur = prev[alert.id];
          return {
            ...prev,
            [alert.id]: {
              ...cur,
              stages: cur.stages.map((s) =>
                s.id === stageId ? { ...s, ...patch } : s
              ),
            },
          };
        });
      };

      window.setTimeout(() => {
        updateStage('retrieval', { status: 'running' });
      }, 150);

      window.setTimeout(() => {
        updateStage('retrieval', {
          status: 'completed',
          outputSummary: `${alert.initialEvidence.length} initial record(s) collected`,
        });
        updateStage('pattern_matching', { status: 'running' });
      }, 650);

      window.setTimeout(() => {
        updateStage('pattern_matching', { status: 'completed' });
        updateStage('reasoning', { status: 'running' });
      }, 1200);

      const conf = alert.calibratedConfidence;
      const isBorderline =
        conf !== null &&
        Math.abs(conf - settings.classificationThreshold) < settings.uncertaintyDelta &&
        settings.researchCondition === 'investigation_bounded_requery' &&
        maxRounds > 0;

      if (isBorderline && alert.requeryPoolRound1 && alert.requeryPoolRound1.length > 0) {
        window.setTimeout(() => {
          setRuns((prev) => {
            const cur = prev[alert.id];
            const r1 = alert.requeryPoolRound1 || [];
            return {
              ...prev,
              [alert.id]: {
                ...cur,
                status: 'Re-querying',
                currentRound: 1,
                uncertaintyTriggered: true,
                uncertaintyReason: `abs(${conf.toFixed(2)} - ${settings.classificationThreshold.toFixed(2)}) < ${settings.uncertaintyDelta.toFixed(2)}`,
                evidenceCollected: [...cur.evidenceCollected, ...r1],
                requeryHistory: [
                  {
                    round: 1,
                    reason: `Borderline confidence (${conf.toFixed(2)}); querying same_source_ip`,
                    requestedAction: 'same_source_ip',
                    additionalEvidenceCount: r1.length,
                    retrievedIds: r1.map((e) => e.id),
                    updatedConfidence: Math.min(0.95, Number((conf + 0.08).toFixed(2))),
                    statusAfterRound: 'Re-querying',
                  },
                ],
              },
            };
          });
        }, 1750);

        if (maxRounds >= 2 && alert.requeryPoolRound2 && alert.requeryPoolRound2.length > 0) {
          window.setTimeout(() => {
            setRuns((prev) => {
              const cur = prev[alert.id];
              const r2 = alert.requeryPoolRound2 || [];
              const nextConf = Math.min(0.95, Number((conf + 0.19).toFixed(2)));
              return {
                ...prev,
                [alert.id]: {
                  ...cur,
                  status: 'FINALIZE',
                  currentRound: 2,
                  calibratedConfidence: nextConf,
                  evidenceCollected: [...cur.evidenceCollected, ...r2],
                  requeryHistory: [
                    ...cur.requeryHistory,
                    {
                      round: 2,
                      reason: 'Expanding context via same_destination_ip',
                      requestedAction: 'same_destination_ip',
                      additionalEvidenceCount: r2.length,
                      retrievedIds: r2.map((e) => e.id),
                      updatedConfidence: nextConf,
                      statusAfterRound: 'FINALIZE',
                    },
                  ],
                },
              };
            });
            updateStage('reasoning', {
              status: 'completed',
              outputSummary: 'FINALIZE after 2 bounded re-query rounds',
            });
            updateStage('explanation', { status: 'running' });
          }, 2550);

          window.setTimeout(() => {
            setRuns((prev) => ({
              ...prev,
              [alert.id]: {
                ...prev[alert.id],
                explanationGenerated: true,
              },
            }));
            updateStage('explanation', {
              status: 'completed',
              outputSummary: 'Read-only explanation saved',
            });
            setIsRunning(false);
          }, 3150);
          return;
        }
      }

      window.setTimeout(() => {
        const outcome =
          conf === null || conf < 0.55 ? 'NEEDS_REVIEW' : 'FINALIZE';
        setRuns((prev) => ({
          ...prev,
          [alert.id]: {
            ...prev[alert.id],
            status: outcome,
          },
        }));
        updateStage('reasoning', {
          status: 'completed',
          outputSummary: `${outcome} (no re-query required)`,
        });
        updateStage('explanation', { status: 'running' });
      }, 1750);

      window.setTimeout(() => {
        setRuns((prev) => ({
          ...prev,
          [alert.id]: {
            ...prev[alert.id],
            explanationGenerated: true,
          },
        }));
        updateStage('explanation', {
          status: 'completed',
          outputSummary: 'Read-only explanation saved',
        });
        setIsRunning(false);
      }, 2300);
    },
    [settings]
  );

  const handleStartInvestigation = useCallback(() => {
    if (isRunning) return;
    setIsRunning(true);
    const alert = selectedAlert;
    const maxRounds = Math.min(2, settings.maxRequeryRounds);

    setRuns((prev) => ({
      ...prev,
      [alert.id]: {
        ...buildInitialRun(alert, maxRounds),
        status: 'Investigating',
      },
    }));

    if (backendConnected && selectedModelId) {
      const numericFeatures: Record<string, number | null> = {};
      Object.entries(alert.inputFeatures).forEach(([k, v]) => {
        const key = k.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
        if (typeof v === 'number' && Number.isFinite(v)) {
          numericFeatures[key] = v;
        }
      });
      const protoMap: Record<string, number> = { TCP: 6, UDP: 17, ICMP: 1 };
      const protocolNum = protoMap[alert.protocol.toUpperCase()] ?? null;

      createAlert({
        features: numericFeatures,
        source_ip: alert.sourceEntity,
        destination_ip: alert.destinationEntity,
        source_port: alert.sourcePort,
        destination_port: alert.destinationPort,
        protocol: protocolNum,
      })
        .then((created) =>
          runInvestigation({
            alert_id: created.alert_id,
            model_id: selectedModelId,
            condition: settings.researchCondition,
            generate_explanation: true,
          })
        )
        .then((record: ApiInvestigationRecord) => {
          const mappedEvidence: EvidenceItem[] = record.evidence.map((ev) => ({
            id: ev.evidence_id,
            sourceFile: ev.source_file,
            sourceRow: ev.source_row,
            timestamp: ev.timestamp || alert.timestamp,
            round: ev.retrieval_round,
            action: (ev.retrieval_action as RetrievalAction) || 'initial_alert_flow',
            reason: ev.retrieval_reason,
            relationship: ev.relationship,
            sourceIp: ev.source_ip || alert.sourceEntity,
            destinationIp: ev.destination_ip || alert.destinationEntity,
            sourcePort: ev.source_port ?? alert.sourcePort,
            destinationPort: ev.destination_port ?? alert.destinationPort,
            protocol: ev.protocol !== undefined && ev.protocol !== null ? String(ev.protocol) : alert.protocol,
            features: (ev.features as Record<string, number | string>) || {},
          }));
          const requeryEvents: RequeryEvent[] = record.history
            .filter((h) => h.state === 'REQUERIED')
            .map((h, idx) => ({
              round: idx + 1,
              reason: String(h.detail.reason || record.decision_reason || 'Borderline confidence'),
              requestedAction:
                (h.detail.action as RetrievalAction) || 'same_source_ip',
              additionalEvidenceCount: Number(h.detail.accepted_count ?? 0),
              retrievedIds: Array.isArray(h.detail.accepted_ids)
                ? (h.detail.accepted_ids as string[])
                : [],
              updatedConfidence: record.calibrated_confidence ?? 0,
              statusAfterRound: record.verdict === 'NEEDS_REVIEW' ? 'NEEDS_REVIEW' : 'FINALIZE',
            }));
          const finalStatus =
            record.verdict === 'NEEDS_REVIEW' ? 'NEEDS_REVIEW' : 'FINALIZE';
          const finalLabel = record.predicted_label || alert.predictedLabel;

          setRuns((prev) => ({
            ...prev,
            [alert.id]: {
              ...prev[alert.id],
              status: finalStatus,
              currentRound: record.requery_rounds,
              evidenceCollected:
                mappedEvidence.length > 0 ? mappedEvidence : prev[alert.id].evidenceCollected,
              requeryHistory: requeryEvents,
              finalLabel,
              calibratedConfidence: record.calibrated_confidence,
              uncertaintyTriggered: record.requery_rounds > 0,
              uncertaintyReason: record.decision_reason || 'Evaluated by backend controller',
              explanationGenerated: Boolean(record.explanation),
              explanationText:
                record.explanation?.summary ||
                record.explanation_error ||
                prev[alert.id].explanationText,
              supportingEvidenceIds:
                record.explanation?.evidence_references || record.evidence_ids,
              stages: prev[alert.id].stages.map((s) => ({
                ...s,
                status: 'completed',
                outputSummary:
                  s.id === 'retrieval'
                    ? `${record.evidence_ids.length} record(s) retrieved`
                    : s.id === 'pattern_matching'
                      ? `${finalLabel} (${
                          record.calibrated_confidence !== null
                            ? record.calibrated_confidence.toFixed(2)
                            : 'Uncalibrated'
                        })`
                      : s.id === 'reasoning'
                        ? `${finalStatus} (${record.decision_reason || 'policy'})`
                        : record.explanation
                          ? `Saved (${record.explanation_provider || 'template'})`
                          : record.explanation_error || 'Skipped',
              })),
            },
          }));
          setIsRunning(false);
        })
        .catch((err) => {
          console.warn('Backend investigation unavailable for sample alert, using local simulation:', err);
          runLocalSimulation(alert, maxRounds);
        });
      return;
    }

    runLocalSimulation(alert, maxRounds);
  }, [backendConnected, isRunning, runLocalSimulation, selectedAlert, selectedModelId, settings]);

  return (
    <>
      {!loadingDone && <LoadingScreen onComplete={() => setLoadingDone(true)} />}

      {view === 'landing' ? (
        <LandingPage
          datasetEnv={settings.datasetEnv}
          backendConnected={backendConnected}
          theme={theme}
          onToggleTheme={handleToggleTheme}
          onEnterWorkspace={handleEnterWorkspace}
        />
      ) : (
        <div className="flex h-screen overflow-hidden bg-[#100F12] text-[#E8E1DA]">
          <Sidebar
            activePage={activePage}
            collapsed={sidebarCollapsed}
            onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
            onNavigate={setActivePage}
            onReturnToGlobe={() => setView('landing')}
          />

          <div className="flex flex-1 flex-col overflow-hidden">
            <TopBar
              activePage={activePage}
              datasetEnv={settings.datasetEnv}
              backendConnected={backendConnected}
              searchQuery={searchQuery}
              theme={theme}
              onToggleTheme={handleToggleTheme}
              onSearchChange={setSearchQuery}
              onResetSession={handleResetSession}
              onToggleSidebar={() => setSidebarCollapsed((c) => !c)}
            />

            <main className="verity-workspace-bg flex-1 overflow-y-auto p-6">
              {activePage === 'overview' && (
                <OverviewPage
                  alerts={SAMPLE_ALERTS}
                  runs={runs}
                  onSelectAlert={handleSelectAlert}
                  onOpenQueueWithFilter={handleOpenQueueWithFilter}
                  onNavigate={setActivePage}
                />
              )}
              {activePage === 'queue' && (
                <AlertQueuePage
                  key={`${queueFilter.severity || 'ALL'}-${queueFilter.status || 'ALL'}`}
                  alerts={SAMPLE_ALERTS}
                  runs={runs}
                  searchQuery={searchQuery}
                  initialSeverityFilter={queueFilter.severity || 'ALL'}
                  initialStatusFilter={queueFilter.status || 'ALL'}
                  onSelectAlert={handleSelectAlert}
                />
              )}
              {activePage === 'investigation' && (
                <InvestigationPage
                  alert={selectedAlert}
                  run={selectedRun}
                  settings={settings}
                  isRunning={isRunning}
                  onStartInvestigation={handleStartInvestigation}
                  onOpenEvidence={() => setActivePage('evidence')}
                />
              )}
              {activePage === 'evidence' && (
                <EvidenceExplorerPage
                  alert={selectedAlert}
                  run={selectedRun}
                  alerts={SAMPLE_ALERTS}
                  onSwitchAlert={setSelectedAlertId}
                  onRunInvestigation={handleStartInvestigation}
                />
              )}
              {activePage === 'workflow' && (
                <AgentWorkflowPage
                  alert={selectedAlert}
                  run={selectedRun}
                  isRunning={isRunning}
                  onStartInvestigation={handleStartInvestigation}
                  onResetSession={handleResetSession}
                />
              )}
              {activePage === 'analytics' && (
                <AnalyticsPage settings={settings} experiments={backendExperiments} />
              )}
              {activePage === 'reports' && (
                <ReportsPage
                  alert={selectedAlert}
                  run={selectedRun}
                  experiments={backendExperiments}
                />
              )}
              {activePage === 'settings' && (
                <SettingsPage
                  settings={settings}
                  onUpdateSettings={setSettings}
                  onResetSession={handleResetSession}
                  backendConnected={backendConnected}
                  backendHealth={backendHealth}
                  datasets={backendDatasets}
                  models={backendModels}
                  selectedModelId={selectedModelId}
                  onSelectModelId={setSelectedModelId}
                  onRefreshBackend={refreshBackend}
                />
              )}
            </main>
          </div>
        </div>
      )}
    </>
  );
}

export default App;
