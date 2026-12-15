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
import { DEFAULT_SETTINGS, SAMPLE_ALERTS } from './data/sampleData';
import type {
  AlertRecord,
  InvestigationRunState,
  NavPage,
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

  useEffect(() => {
    fetch('/api/v1/health/live')
      .then((res) => {
        if (res.ok) setBackendConnected(true);
      })
      .catch(() => {
        setBackendConnected(false);
      });
  }, []);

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
  }, [isRunning, selectedAlert, settings]);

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
                <EvidenceExplorerPage alert={selectedAlert} run={selectedRun} />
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
              {activePage === 'analytics' && <AnalyticsPage settings={settings} />}
              {activePage === 'reports' && (
                <ReportsPage alert={selectedAlert} run={selectedRun} />
              )}
              {activePage === 'settings' && (
                <SettingsPage
                  settings={settings}
                  onUpdateSettings={setSettings}
                  onResetSession={handleResetSession}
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
