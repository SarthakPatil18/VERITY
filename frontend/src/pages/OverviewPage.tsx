import React, { useState } from 'react';
import { ArrowRight, Lock, Play, ShieldAlert } from 'lucide-react';
import { TELEMETRY_SERIES } from '../data/sampleData';
import type { AlertRecord, InvestigationRunState, NavPage } from '../types/verity';
import { SeverityBadge, StatusBadge } from '../components/StatusBadge';
import {
  InteractiveDonutChart,
  TelemetryTimelineChart,
} from '../components/InteractiveCharts';

interface OverviewPageProps {
  alerts: AlertRecord[];
  runs: Record<string, InvestigationRunState>;
  onSelectAlert: (alertId: string) => void;
  onOpenQueueWithFilter: (filter: { severity?: string; status?: string }) => void;
  onNavigate: (page: NavPage) => void;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  alerts,
  runs,
  onSelectAlert,
  onOpenQueueWithFilter,
  onNavigate,
}) => {
  const [activeAgentIdx, setActiveAgentIdx] = useState(0);

  const totalAlerts = alerts.length;
  const investigated = alerts.filter((a) => {
    const status = runs[a.id]?.status || a.investigationStatus;
    return status === 'FINALIZE' || status === 'NEEDS_REVIEW';
  }).length;
  const pendingReview = alerts.filter((a) => {
    const status = runs[a.id]?.status || a.investigationStatus;
    return status === 'Pending' || status === 'NEEDS_REVIEW';
  }).length;
  const requeryTriggered = alerts.filter((a) => {
    const r = runs[a.id];
    return (r && r.requeryHistory.length > 0) || a.band === 'borderline';
  }).length;

  const primaryCase = alerts.find((a) => a.isPrimaryCase) || alerts[0];
  const primaryRun = runs[primaryCase.id];

  const severitySegments = [
    {
      label: 'Critical',
      value: alerts.filter((a) => a.severity === 'Critical').length,
      color: '#772B35',
    },
    {
      label: 'High',
      value: alerts.filter((a) => a.severity === 'High').length,
      color: '#A34A48',
    },
    {
      label: 'Medium',
      value: alerts.filter((a) => a.severity === 'Medium').length,
      color: '#A85D35',
    },
    {
      label: 'Low',
      value: alerts.filter((a) => a.severity === 'Low').length,
      color: '#55533B',
    },
  ];

  const statusSegments = [
    {
      label: 'FINALIZE',
      value: alerts.filter(
        (a) => (runs[a.id]?.status || a.investigationStatus) === 'FINALIZE'
      ).length,
      color: '#777451',
    },
    {
      label: 'NEEDS_REVIEW',
      value: alerts.filter(
        (a) => (runs[a.id]?.status || a.investigationStatus) === 'NEEDS_REVIEW'
      ).length,
      color: '#A85D35',
    },
    {
      label: 'Pending',
      value: alerts.filter(
        (a) => (runs[a.id]?.status || a.investigationStatus) === 'Pending'
      ).length,
      color: '#4B1825',
    },
  ];

  const agentModules = [
    {
      name: 'Retrieval Agent',
      status: 'READY',
      metric: 'Max 2 Rounds',
      detail:
        'Queries same_source_ip and same_destination_ip from split-isolated evidence store without ground-truth label access.',
      target: 'evidence' as NavPage,
    },
    {
      name: 'Pattern-Matching Agent',
      status: 'CALIBRATED',
      metric: 'Platt Sigmoid',
      detail:
        'Scores numeric CICFlowMeter features using class-weighted logistic regression and calibrated probability output.',
      target: 'investigation' as NavPage,
    },
    {
      name: 'Reasoning & Confidence',
      status: 'ENFORCING',
      metric: 'delta = 0.15',
      detail:
        'Evaluates abs(p - threshold) < delta and controls bounded re-query execution before committing verdict.',
      target: 'workflow' as NavPage,
    },
    {
      name: 'Explanation Agent',
      status: 'READ-ONLY',
      metric: 'Post-Verdict',
      detail:
        'Synthesizes structured evidence-backed rationale after save_verdict; strictly isolated from verdict state.',
      target: 'reports' as NavPage,
    },
  ];

  return (
    <div className="space-y-5">
      {/* Top Interactive KPI Strip + Primary Spotlight */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:col-span-7">
          {[
            {
              label: 'Total Alerts',
              value: totalAlerts,
              note: 'Active queue',
              action: () => onOpenQueueWithFilter({}),
            },
            {
              label: 'Investigated',
              value: investigated,
              note: 'Verdict committed',
              action: () => onOpenQueueWithFilter({ status: 'FINALIZE' }),
            },
            {
              label: 'Pending Review',
              value: pendingReview,
              note: 'Queue or NEEDS_REVIEW',
              action: () => onOpenQueueWithFilter({ status: 'Pending' }),
            },
            {
              label: 'Re-query Eligible',
              value: requeryTriggered,
              note: 'Borderline band',
              action: () => onSelectAlert(primaryCase.id),
            },
          ].map((card) => (
            <button
              key={card.label}
              onClick={card.action}
              className="verity-panel group rounded p-4 text-left hover:border-[#A85D35] cursor-pointer"
            >
              <div className="flex items-center justify-between text-[10px] font-medium uppercase tracking-wider text-[#77716F]">
                <span>{card.label}</span>
                <ArrowRight className="h-3 w-3 opacity-0 transition-opacity group-hover:opacity-100 text-[#A85D35]" />
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold text-[#E8E1DA]">
                {card.value}
              </div>
              <div className="mt-1 text-[11px] text-[#A69B96]">{card.note}</div>
            </button>
          ))}
        </div>

        {/* Active Spotlight Case */}
        <div className="verity-panel flex flex-col justify-between rounded border-[#772B35]/70 p-4 hover:border-[#A34A48] xl:col-span-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#A34A48]" />
              <span className="font-mono text-[11px] uppercase tracking-wider text-[#A85D35]">
                Priority Borderline Spotlight
              </span>
            </div>
            <StatusBadge status={primaryRun?.status || primaryCase.investigationStatus} />
          </div>

          <div className="mt-2 flex items-baseline justify-between">
            <div>
              <div className="font-mono text-sm font-semibold text-[#E8E1DA]">
                {primaryCase.id} | {primaryCase.eventType}
              </div>
              <div className="mt-0.5 font-mono text-[11px] text-[#A69B96]">
                {primaryCase.sourceEntity} to {primaryCase.destinationEntity}:
                {primaryCase.destinationPort}
              </div>
            </div>
            <div className="text-right font-mono">
              <div className="text-sm font-semibold text-[#E8E1DA]">
                {(
                  primaryRun?.calibratedConfidence ?? primaryCase.calibratedConfidence
                )?.toFixed(2)}
              </div>
              <div className="text-[10px] text-[#77716F]">Calibrated P</div>
            </div>
          </div>

          <div className="mt-3 flex items-center justify-between border-t border-[#383137] pt-2.5">
            <span className="font-mono text-[11px] text-[#A69B96]">
              Rounds: {primaryRun?.currentRound ?? 0} / 2
            </span>
            <button
              onClick={() => onSelectAlert(primaryCase.id)}
              className="flex items-center gap-1.5 rounded border border-[#772B35] bg-[#4B1825] px-3 py-1 text-xs font-medium text-[#E8E1DA] transition-colors hover:bg-[#772B35] cursor-pointer"
            >
              <Play className="h-3 w-3" />
              Investigate Case
            </button>
          </div>
        </div>
      </div>

      {/* Main Bento Grid: Telemetry Chart + Interactive Donuts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="verity-panel rounded p-4 lg:col-span-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
                Triage Throughput and Re-query Telemetry
              </h3>
              <p className="text-[11px] text-[#77716F]">
                Hover time windows to inspect alert volume, finalizations, and latency
              </p>
            </div>
            <div className="flex items-center gap-3 font-mono text-[10px]">
              <span className="text-[#A34A48]">Alerts</span>
              <span className="text-[#777451]">Finalized</span>
              <span className="text-[#A85D35]">Re-queried</span>
            </div>
          </div>
          <TelemetryTimelineChart data={TELEMETRY_SERIES} />
        </div>

        <div className="verity-panel rounded p-4 lg:col-span-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            Alert Severity Mix
          </h3>
          <p className="mb-4 text-[11px] text-[#77716F]">
            Click a slice to filter Alert Queue
          </p>
          <InteractiveDonutChart
            segments={severitySegments}
            centerLabel="Alerts"
            onSelectSegment={(label) => onOpenQueueWithFilter({ severity: label })}
          />
        </div>

        <div className="verity-panel rounded p-4 lg:col-span-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            Investigation Outcomes
          </h3>
          <p className="mb-4 text-[11px] text-[#77716F]">
            Click a slice to inspect cases
          </p>
          <InteractiveDonutChart
            segments={statusSegments}
            centerLabel="Cases"
            onSelectSegment={(label) => onOpenQueueWithFilter({ status: label })}
          />
        </div>
      </div>

      {/* Bottom Asymmetric Row: Interactive Agent Matrix + Recent Cases Table */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="verity-panel rounded p-4 lg:col-span-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Agent Architecture Matrix
            </h3>
            <span className="font-mono text-[10px] text-[#77716F]">
              Select component
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2">
            {agentModules.map((mod, idx) => {
              const active = idx === activeAgentIdx;
              return (
                <button
                  key={mod.name}
                  onClick={() => setActiveAgentIdx(idx)}
                  onMouseEnter={() => setActiveAgentIdx(idx)}
                  className={`rounded border p-2.5 text-left transition-all cursor-pointer ${
                    active
                      ? 'border-[#A85D35] bg-[#292329]'
                      : 'border-[#383137] bg-[#171519] hover:border-[#55533B]'
                  }`}
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-[#777451]">{mod.status}</span>
                    {mod.name === 'Explanation Agent' && (
                      <Lock className="h-3 w-3 text-[#896343]" />
                    )}
                  </div>
                  <div className="mt-1 text-xs font-medium text-[#E8E1DA]">
                    {mod.name}
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-[#A85D35]">
                    {mod.metric}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="mt-3 flex items-center justify-between gap-3 rounded border border-[#383137] bg-[#171519] p-3 text-xs">
            <p className="text-[#A69B96]">{agentModules[activeAgentIdx].detail}</p>
            <button
              onClick={() => onNavigate(agentModules[activeAgentIdx].target)}
              className="shrink-0 rounded border border-[#383137] bg-[#201D21] px-2.5 py-1 font-mono text-[11px] text-[#E8E1DA] hover:border-[#A85D35] cursor-pointer"
            >
              Open
            </button>
          </div>
        </div>

        <div className="verity-panel rounded lg:col-span-7">
          <div className="flex items-center justify-between border-b border-[#383137] px-4 py-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Recent Investigation Cases
            </h3>
            <button
              onClick={() => onOpenQueueWithFilter({})}
              className="text-xs text-[#A85D35] hover:underline cursor-pointer"
            >
              Open Full Queue
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#383137] bg-[#171519] text-[11px] uppercase tracking-wider text-[#77716F]">
                <tr>
                  <th className="px-4 py-2.5">Alert ID</th>
                  <th className="px-4 py-2.5">Dataset</th>
                  <th className="px-4 py-2.5">Event Type</th>
                  <th className="px-4 py-2.5">Severity</th>
                  <th className="px-4 py-2.5">Confidence</th>
                  <th className="px-4 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#383137]/60">
                {alerts.slice(0, 5).map((alert) => {
                  const run = runs[alert.id];
                  const status = run?.status || alert.investigationStatus;
                  const conf = run?.calibratedConfidence ?? alert.calibratedConfidence;
                  return (
                    <tr
                      key={alert.id}
                      onClick={() => onSelectAlert(alert.id)}
                      className="transition-colors hover:bg-[#292329] cursor-pointer"
                    >
                      <td className="px-4 py-2.5 font-mono font-medium text-[#E8E1DA]">
                        {alert.id}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#A69B96]">
                        {alert.dataset}
                      </td>
                      <td className="px-4 py-2.5 text-[#E8E1DA]">{alert.eventType}</td>
                      <td className="px-4 py-2.5">
                        <SeverityBadge severity={alert.severity} />
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#E8E1DA]">
                        {conf !== null ? conf.toFixed(2) : 'Uncalibrated'}
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge status={status} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
