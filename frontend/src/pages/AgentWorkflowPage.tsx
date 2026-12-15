import React, { useState } from 'react';
import { ArrowRight, Lock, Play, RefreshCw, RotateCcw } from 'lucide-react';
import type { AlertRecord, InvestigationRunState } from '../types/verity';

interface AgentWorkflowPageProps {
  alert: AlertRecord;
  run: InvestigationRunState;
  isRunning: boolean;
  onStartInvestigation: () => void;
  onResetSession: () => void;
}

const NODE_DETAILS: Record<string, string> = {
  retrieval:
    'Queries the split-isolated evidence store using same_source_ip and same_destination_ip. Duplicate IDs and label columns are excluded.',
  pattern_matching:
    'Runs class-weighted logistic regression with Platt calibration over numeric flow features. Neighbor flows do not overwrite raw alert scores.',
  reasoning:
    'Evaluates calibrated confidence against finalize_confidence (0.85) and review_confidence (0.55) or uncertainty window abs(p - threshold) < delta.',
  explanation:
    'Runs strictly after verdict commit. Cites logistic feature contributions and retrieved evidence IDs. Any attempt to mutate verdict fields is discarded.',
};

export const AgentWorkflowPage: React.FC<AgentWorkflowPageProps> = ({
  alert,
  run,
  isRunning,
  onStartInvestigation,
  onResetSession,
}) => {
  const [selectedNode, setSelectedNode] = useState<string>('reasoning');
  const getStageStatus = (id: string) =>
    run.stages.find((s) => s.id === id)?.status || 'idle';

  const nodeStyle = (id: string, status: string, isReadOnly?: boolean) => {
    const selectedRing = selectedNode === id ? 'ring-1 ring-[#A85D35]' : '';
    if (status === 'running')
      return `border-[#A85D35] bg-[#A85D35]/15 ${selectedRing}`;
    if (status === 'completed')
      return isReadOnly
        ? `border-[#896343] bg-[#896343]/15 ${selectedRing}`
        : `border-[#55533B] bg-[#55533B]/20 ${selectedRing}`;
    return `border-[#383137] bg-[#171519] hover:border-[#55533B] ${selectedRing}`;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#383137] bg-[#201D21] px-4 py-3">
        <div className="text-xs">
          <span className="text-[#77716F]">Workflow Target: </span>
          <span className="font-mono font-semibold text-[#E8E1DA]">{alert.id}</span>
          <span className="ml-3 font-mono text-[#A69B96]">
            Re-query Rounds: {run.currentRound} / {run.maxRounds}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={onResetSession}
            className="flex items-center gap-1.5 rounded border border-[#383137] bg-[#171519] px-3 py-1.5 text-xs text-[#A69B96] hover:border-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
          <button
            onClick={onStartInvestigation}
            disabled={isRunning}
            className="flex items-center gap-2 rounded border border-[#772B35] bg-[#4B1825] px-4 py-1.5 text-xs font-medium text-[#E8E1DA] hover:bg-[#772B35] disabled:opacity-50 cursor-pointer"
          >
            {isRunning ? (
              <>
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                Executing...
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" />
                Run Step-by-Step
              </>
            )}
          </button>
        </div>
      </div>

      {/* Architecture Flow Diagram */}
      <div className="rounded border border-[#383137] bg-[#201D21] p-6">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            VERITY Four-Component Architecture
          </h3>
          <span className="font-mono text-[11px] text-[#77716F]">
            Click any component node to inspect constraints
          </span>
        </div>

        <div className="mt-6 flex flex-col items-stretch gap-4 lg:flex-row lg:items-center lg:justify-between">
          <button
            onClick={() => setSelectedNode('retrieval')}
            className={`flex-1 rounded border p-4 text-left transition-all cursor-pointer ${nodeStyle(
              'retrieval',
              getStageStatus('retrieval')
            )}`}
          >
            <div className="font-mono text-[10px] uppercase text-[#77716F]">
              01 / Evidence
            </div>
            <div className="mt-1 text-sm font-semibold text-[#E8E1DA]">
              Retrieval Agent
            </div>
            <p className="mt-1 text-xs text-[#A69B96]">
              Collects initial alert flow and bounded relationship records.
            </p>
            <div className="mt-2 font-mono text-[11px] text-[#A85D35]">
              Status: {getStageStatus('retrieval')}
            </div>
          </button>

          <ArrowRight className="mx-auto h-4 w-4 shrink-0 text-[#77716F]" />

          <button
            onClick={() => setSelectedNode('pattern_matching')}
            className={`flex-1 rounded border p-4 text-left transition-all cursor-pointer ${nodeStyle(
              'pattern_matching',
              getStageStatus('pattern_matching')
            )}`}
          >
            <div className="font-mono text-[10px] uppercase text-[#77716F]">
              02 / Classifier
            </div>
            <div className="mt-1 text-sm font-semibold text-[#E8E1DA]">
              Pattern-Matching Agent
            </div>
            <p className="mt-1 text-xs text-[#A69B96]">
              Scores alert flow with calibrated logistic regression.
            </p>
            <div className="mt-2 font-mono text-[11px] text-[#A85D35]">
              Status: {getStageStatus('pattern_matching')}
            </div>
          </button>

          <ArrowRight className="mx-auto h-4 w-4 shrink-0 text-[#77716F]" />

          <button
            onClick={() => setSelectedNode('reasoning')}
            className={`flex-1 rounded border p-4 text-left transition-all cursor-pointer ${nodeStyle(
              'reasoning',
              getStageStatus('reasoning')
            )}`}
          >
            <div className="font-mono text-[10px] uppercase text-[#77716F]">
              03 / Stopping Policy
            </div>
            <div className="mt-1 text-sm font-semibold text-[#E8E1DA]">
              Reasoning &amp; Confidence
            </div>
            <p className="mt-1 text-xs text-[#A69B96]">
              Checks uncertainty band; triggers bounded re-query (max 2).
            </p>
            <div className="mt-2 font-mono text-[11px] text-[#A85D35]">
              Status: {getStageStatus('reasoning')}
            </div>
          </button>

          <ArrowRight className="mx-auto h-4 w-4 shrink-0 text-[#77716F]" />

          <button
            onClick={() => setSelectedNode('explanation')}
            className={`flex-1 rounded border border-dashed p-4 text-left transition-all cursor-pointer ${nodeStyle(
              'explanation',
              getStageStatus('explanation'),
              true
            )}`}
          >
            <div className="flex items-center justify-between font-mono text-[10px] uppercase text-[#896343]">
              <span>04 / Post-Verdict</span>
              <span className="inline-flex items-center gap-1">
                <Lock className="h-3 w-3" /> Read-Only
              </span>
            </div>
            <div className="mt-1 text-sm font-semibold text-[#E8E1DA]">
              Explanation Agent
            </div>
            <p className="mt-1 text-xs text-[#A69B96]">
              Generates evidence-backed summary; cannot alter verdict.
            </p>
            <div className="mt-2 font-mono text-[11px] text-[#896343]">
              Status: {getStageStatus('explanation')}
            </div>
          </button>
        </div>

        {/* Feedback Loop Indicator */}
        <div className="mt-5 rounded border border-[#A85D35]/40 bg-[#171519] px-4 py-2.5 text-xs text-[#A69B96]">
          <span className="font-mono text-[#A85D35]">FEEDBACK PATH: </span>
          Reasoning &amp; Confidence returns to Retrieval Agent when{' '}
          <span className="font-mono text-[#E8E1DA]">abs(p - threshold) &lt; delta</span>{' '}
          and <span className="font-mono text-[#E8E1DA]">round &lt; 2</span>.
        </div>

        {/* Selected Node Architectural Contract */}
        <div className="mt-4 rounded border border-[#383137] bg-[#131216] p-4 text-xs">
          <div className="font-mono text-[11px] uppercase tracking-wider text-[#A85D35]">
            Selected Component Specification: {selectedNode.replace('_', ' ')}
          </div>
          <p className="mt-1.5 leading-relaxed text-[#E8E1DA]">
            {NODE_DETAILS[selectedNode]}
          </p>
        </div>
      </div>
    </div>
  );
};
