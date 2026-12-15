import React, { useState } from 'react';
import {
  Activity,
  ArrowRight,
  ChevronRight,
  Database,
  Globe2,
  Lock,
  ShieldCheck,
} from 'lucide-react';
import { GlobeCanvas } from './GlobeCanvas';
import { ThemeToggle } from './ThemeToggle';
import { GLOBE_NODES } from '../data/sampleData';
import type { DatasetEnv, GlobeNode, NavPage } from '../types/verity';

interface LandingPageProps {
  datasetEnv: DatasetEnv;
  backendConnected: boolean;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  onEnterWorkspace: (page?: NavPage) => void;
}

const PIPELINE_STAGES: {
  id: string;
  order: string;
  title: string;
  summary: string;
  contract: string;
  targetPage: NavPage;
}[] = [
  {
    id: 'retrieval',
    order: '01',
    title: 'Retrieval Agent',
    summary: 'Collects the alert flow and bounded neighbor flows.',
    contract: 'Queries same_source_ip and same_destination_ip within the alert split; no label access.',
    targetPage: 'evidence',
  },
  {
    id: 'pattern',
    order: '02',
    title: 'Pattern-Matching Agent',
    summary: 'Scores numeric flow features with class-weighted logistic regression.',
    contract: 'Emits raw predict_proba and Platt-calibrated confidence separately.',
    targetPage: 'investigation',
  },
  {
    id: 'reasoning',
    order: '03',
    title: 'Reasoning & Confidence',
    summary: 'Checks calibrated confidence against 0.55 and 0.85 thresholds.',
    contract: 'Runs at most 2 re-query rounds before finalizing BENIGN/MALICIOUS or NEEDS_REVIEW.',
    targetPage: 'workflow',
  },
  {
    id: 'explanation',
    order: '04',
    title: 'Read-Only Explanation',
    summary: 'Writes a post-verdict summary after commit.',
    contract: 'Cites top logistic contributions and evidence IDs; cannot alter the saved verdict.',
    targetPage: 'reports',
  },
];

const RESEARCH_CONDITIONS = [
  {
    id: 'A',
    name: 'Conventional ML Baseline',
    detail: 'Classifier scores alert flow only. Zero neighborhood retrieval.',
  },
  {
    id: 'B',
    name: 'Investigation Without Re-query',
    detail: 'Initial evidence plus stopping policy with re-query disabled.',
  },
  {
    id: 'C',
    name: 'Bounded Re-query (Max 2)',
    detail: 'Uncertainty-triggered context expansion capped at two rounds.',
  },
  {
    id: 'D',
    name: 'Oracle Retrieval',
    detail: 'Full single-pass relationship neighborhood benchmark.',
  },
];

export const LandingPage: React.FC<LandingPageProps> = ({
  datasetEnv,
  backendConnected,
  theme,
  onToggleTheme,
  onEnterWorkspace,
}) => {
  const [selectedNode, setSelectedNode] = useState<GlobeNode>(GLOBE_NODES[0]);
  const [hoveredNode, setHoveredNode] = useState<{
    node: GlobeNode;
    x: number;
    y: number;
  } | null>(null);
  const [activeStageId, setActiveStageId] = useState<string>('reasoning');
  const [activeCondition, setActiveCondition] = useState<string>('C');

  const activeStage =
    PIPELINE_STAGES.find((s) => s.id === activeStageId) || PIPELINE_STAGES[0];

  return (
    <div className="verity-stage-bg relative flex min-h-screen flex-col justify-between overflow-x-hidden px-6 py-5 text-[#E8E1DA] lg:px-8">
      {/* Full-Stage Centered Interactive 3D Earth Globe */}
      <div className="absolute inset-0 z-0 flex items-center justify-center">
        <div className="relative h-[78vh] w-full max-w-[920px]">
          <GlobeCanvas
            nodes={GLOBE_NODES}
            selectedNodeId={selectedNode.id}
            theme={theme}
            onSelectNode={(node) => setSelectedNode(node)}
            onHoverNode={(node, pos) =>
              setHoveredNode(node && pos ? { node, x: pos.x, y: pos.y } : null)
            }
          />

          {hoveredNode && (
            <div
              className="verity-float-panel pointer-events-none absolute z-30 w-56 rounded p-3"
              style={{
                left: Math.min(Math.max(hoveredNode.x + 14, 16), 620),
                top: Math.max(hoveredNode.y - 24, 16),
              }}
            >
              <div className="font-mono text-[10px] uppercase text-[#A85D35]">
                {hoveredNode.node.dataset}
              </div>
              <div className="text-xs font-semibold text-[#E8E1DA]">
                {hoveredNode.node.name}
              </div>
              <div className="mt-0.5 text-[11px] text-[#A69B96]">
                {hoveredNode.node.region}
              </div>
              <div className="mt-1 font-mono text-[10px] text-[#777451]">
                Click marker to inspect node
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Top Bar */}
      <header className="pointer-events-none relative z-20 flex flex-wrap items-center justify-between gap-4 border-b border-[#383137]/70 pb-4">
        <div className="pointer-events-auto flex items-center gap-3">
          <div className="verity-float-panel flex h-9 w-9 items-center justify-center rounded">
            <Globe2 className="h-4 w-4 text-[#A85D35]" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-[0.22em] text-[#E8E1DA]">
              VERITY
            </h1>
            <p className="text-[11px] tracking-wide text-[#A69B96]">
              Verified, Evidence-based Reasoning and Investigative Triage
            </p>
          </div>
        </div>

        <div className="pointer-events-auto flex flex-wrap items-center gap-2.5">
          <div className="verity-float-panel flex items-center gap-2 rounded px-3 py-1.5 text-xs">
            <span
              className={`h-2 w-2 rounded-full ${
                backendConnected ? 'bg-[#777451]' : 'bg-[#A85D35]'
              }`}
            />
            <span className="text-[#A69B96]">
              {backendConnected ? 'API Online' : 'Local Telemetry Store'}
            </span>
          </div>

          <div className="verity-float-panel hidden rounded px-3 py-1.5 font-mono text-xs text-[#A69B96] sm:block">
            CORPUS: {datasetEnv}
          </div>

          <ThemeToggle theme={theme} onToggle={onToggleTheme} />

          <button
            onClick={() => onEnterWorkspace('overview')}
            className="flex items-center gap-2 rounded border border-[#772B35] bg-[#4B1825] px-4 py-1.5 text-xs font-medium text-[#E8E1DA] shadow-lg transition-all hover:border-[#A34A48] hover:bg-[#772B35] cursor-pointer"
          >
            Enter Investigation Workspace
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      {/* Hovering Left & Right Panels flanking the central Globe */}
      <main className="pointer-events-none relative z-10 my-auto flex flex-col justify-between gap-6 py-4 lg:flex-row lg:items-center">
        {/* Left Hovering Column */}
        <section className="verity-enter verity-enter-delay-1 pointer-events-auto w-full space-y-4 lg:w-[340px] xl:w-[370px]">
          <div className="verity-float-panel rounded p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#A85D35]">
                Post-Alert Triage
              </span>
              <ShieldCheck className="h-4 w-4 text-[#777451]" />
            </div>
            <h2 className="mt-1.5 text-sm font-semibold text-[#E8E1DA]">
              Bounded Context Lookup
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[#A69B96]">
              Scores each alert flow with calibrated logistic regression. When confidence
              lands in the borderline band (0.55–0.85), the controller runs at most two
              targeted lookups before committing a verdict and a read-only explanation.
            </p>
          </div>

          <div className="verity-float-panel rounded p-4">
            <div className="mb-3 flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#77716F]">
                Interactive Investigation Pipeline
              </span>
              <span className="font-mono text-[10px] text-[#A69B96]">
                Select stage
              </span>
            </div>

            <div className="space-y-1.5">
              {PIPELINE_STAGES.map((stage) => {
                const isActive = stage.id === activeStageId;
                return (
                  <button
                    key={stage.id}
                    onClick={() => setActiveStageId(stage.id)}
                    onMouseEnter={() => setActiveStageId(stage.id)}
                    className={`flex w-full items-center justify-between rounded border px-3 py-2 text-left transition-all cursor-pointer ${
                      isActive
                        ? 'border-[#A85D35] bg-[#201D21]'
                        : 'border-[#383137]/80 bg-[#131216]/75 hover:border-[#55533B]'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono text-[11px] text-[#A85D35]">
                        {stage.order}
                      </span>
                      <span className="text-xs font-medium text-[#E8E1DA]">
                        {stage.title}
                      </span>
                    </div>
                    {stage.id === 'explanation' ? (
                      <Lock className="h-3.5 w-3.5 text-[#896343]" />
                    ) : (
                      <ChevronRight
                        className={`h-3.5 w-3.5 transition-transform ${
                          isActive ? 'translate-x-0.5 text-[#E8E1DA]' : 'text-[#77716F]'
                        }`}
                      />
                    )}
                  </button>
                );
              })}
            </div>

            <div
              key={activeStage.id}
              className="verity-enter mt-3 rounded border border-[#383137]/80 bg-[#100F12]/80 p-3 text-xs"
            >
              <div className="font-medium text-[#E8E1DA]">{activeStage.summary}</div>
              <div className="mt-1 text-[11px] text-[#A69B96]">
                {activeStage.contract}
              </div>
              <button
                onClick={() => onEnterWorkspace(activeStage.targetPage)}
                className="mt-2 inline-flex items-center gap-1 font-mono text-[11px] text-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
              >
                Open {activeStage.title} View
                <ArrowRight className="h-3 w-3" />
              </button>
            </div>
          </div>
        </section>

        {/* Center Bottom Controls (leaving globe open in middle!) */}
        <div className="verity-enter verity-enter-delay-2 pointer-events-auto mt-auto flex flex-col items-center gap-2.5 self-center pb-2 lg:translate-y-44">
          <div className="verity-float-panel flex items-center gap-2 rounded-full px-3.5 py-1 text-[11px] font-mono text-[#A69B96]">
            <span>Drag to rotate Earth</span>
            <span className="text-[#77716F]">|</span>
            <span>Scroll to zoom</span>
            <span className="text-[#77716F]">|</span>
            <span>Click nodes</span>
          </div>

          <div className="flex flex-wrap justify-center gap-1.5">
            {GLOBE_NODES.map((node) => {
              const selected = node.id === selectedNode.id;
              return (
                <button
                  key={node.id}
                  onClick={() => setSelectedNode(node)}
                  className={`rounded border px-2.5 py-1 font-mono text-[10px] backdrop-blur-md transition-all cursor-pointer ${
                    selected
                      ? 'border-[#A85D35] bg-[#4B1825]/80 text-[#E8E1DA]'
                      : 'border-[#383137] bg-[#171519]/75 text-[#A69B96] hover:border-[#55533B] hover:text-[#E8E1DA]'
                  }`}
                >
                  {node.dataset}
                </button>
              );
            })}
          </div>
        </div>

        {/* Right Hovering Column */}
        <section className="verity-enter verity-enter-delay-3 pointer-events-auto w-full space-y-4 lg:w-[340px] xl:w-[370px]">
          <div className="verity-float-panel rounded p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#A85D35]">
                Selected Globe Node
              </span>
              <span className="rounded border border-[#55533B] bg-[#55533B]/20 px-2 py-0.5 font-mono text-[10px] text-[#E8E1DA]">
                {selectedNode.status}
              </span>
            </div>

            <h3 className="mt-2 text-sm font-semibold text-[#E8E1DA]">
              {selectedNode.name}
            </h3>
            <div className="mt-0.5 font-mono text-[11px] text-[#77716F]">
              {selectedNode.region} ({selectedNode.lat.toFixed(2)},{' '}
              {selectedNode.lon.toFixed(2)})
            </div>

            <p className="mt-2 text-xs leading-relaxed text-[#A69B96]">
              {selectedNode.description}
            </p>

            <div className="mt-3 flex items-center justify-between border-t border-[#383137]/70 pt-3 text-xs">
              <div className="flex items-center gap-2 font-mono text-[11px] text-[#A69B96]">
                <Database className="h-3.5 w-3.5 text-[#896343]" />
                <span>{selectedNode.role}</span>
              </div>
              <button
                onClick={() => onEnterWorkspace(selectedNode.targetPage)}
                className="flex items-center gap-1 rounded border border-[#772B35] bg-[#4B1825]/80 px-2.5 py-1 text-[11px] font-medium text-[#E8E1DA] hover:bg-[#772B35] cursor-pointer"
              >
                Inspect
                <ArrowRight className="h-3 w-3" />
              </button>
            </div>
          </div>

          <div className="verity-float-panel rounded p-4">
            <div className="mb-2.5 flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#77716F]">
                Evaluated Research Conditions
              </span>
              <Activity className="h-3.5 w-3.5 text-[#A85D35]" />
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {RESEARCH_CONDITIONS.map((cond) => {
                const active = activeCondition === cond.id;
                return (
                  <button
                    key={cond.id}
                    onClick={() => setActiveCondition(cond.id)}
                    onMouseEnter={() => setActiveCondition(cond.id)}
                    className={`rounded border p-2.5 text-left transition-all cursor-pointer ${
                      active
                        ? 'border-[#A85D35] bg-[#201D21]'
                        : 'border-[#383137]/80 bg-[#131216]/75 hover:border-[#55533B]'
                    }`}
                  >
                    <div className="font-mono text-[10px] text-[#A85D35]">
                      Condition {cond.id}
                    </div>
                    <div className="mt-0.5 text-xs font-medium text-[#E8E1DA]">
                      {cond.name}
                    </div>
                    <div className="mt-1 text-[11px] leading-snug text-[#77716F]">
                      {cond.detail}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </section>
      </main>

      {/* Bottom Footer */}
      <footer className="pointer-events-none relative z-20 flex flex-wrap items-center justify-between gap-2 border-t border-[#383137]/60 pt-3 text-xs text-[#77716F]">
        <span>VERITY Security Investigation and Triage Platform</span>
        <div className="flex items-center gap-4 font-mono">
          <span>v0.1.0</span>
          <span>Corpus: {datasetEnv}</span>
        </div>
      </footer>
    </div>
  );
};
