import React from 'react';
import { Download, FileSpreadsheet, FileText } from 'lucide-react';
import type { ApiExperiment } from '../api/verityClient';
import type { AlertRecord, InvestigationRunState } from '../types/verity';
import { StatusBadge } from '../components/StatusBadge';

interface ReportsPageProps {
  alert: AlertRecord;
  run: InvestigationRunState;
  experiments?: ApiExperiment[];
}

function downloadBlob(content: string, filename: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const ReportsPage: React.FC<ReportsPageProps> = ({
  alert,
  run,
  experiments = [],
}) => {
  const handleExportJson = () => {
    const payload = {
      reportType: 'VERITY_INVESTIGATION_REPORT',
      generatedAt: new Date().toISOString(),
      alert: {
        id: alert.id,
        dataset: alert.dataset,
        eventType: alert.eventType,
        source: `${alert.sourceEntity}:${alert.sourcePort}`,
        destination: `${alert.destinationEntity}:${alert.destinationPort}`,
        timestamp: alert.timestamp,
      },
      classifierVerdict: {
        label: run.finalLabel,
        calibratedConfidence: run.calibratedConfidence,
        outcome: run.status,
      },
      retrievalHistory: run.requeryHistory,
      evidenceCollected: run.evidenceCollected.map((e) => ({
        id: e.id,
        sourceFile: e.sourceFile,
        sourceRow: e.sourceRow,
        round: e.round,
        action: e.action,
        relationship: e.relationship,
      })),
      readOnlyExplanation: run.explanationText,
    };

    downloadBlob(
      JSON.stringify(payload, null, 2),
      `${alert.id}-verity-report.json`,
      'application/json',
    );
  };

  const handleExportMarkdown = () => {
    const confidenceStr =
      run.calibratedConfidence !== null ? run.calibratedConfidence.toFixed(3) : 'Uncalibrated';
    const evidenceLines = run.evidenceCollected
      .map(
        (e) =>
          `| ${e.id} | ${e.round} | ${e.action} | ${e.relationship} | ${e.sourceFile}:${e.sourceRow} |`,
      )
      .join('\n');
    const md = [
      `# VERITY Investigation Report: ${alert.id}`,
      '',
      `- **Generated:** ${new Date().toISOString()}`,
      `- **Dataset:** ${alert.dataset}`,
      `- **Event Type:** ${alert.eventType}`,
      `- **Flow:** ${alert.sourceEntity}:${alert.sourcePort} -> ${alert.destinationEntity}:${alert.destinationPort}`,
      `- **Verdict:** ${run.finalLabel} (${run.status})`,
      `- **Calibrated Confidence:** ${confidenceStr}`,
      `- **Re-query Rounds:** ${run.currentRound}`,
      '',
      '## Evidence Chain',
      '| ID | Round | Action | Relationship | Source |',
      '| --- | --- | --- | --- | --- |',
      evidenceLines || '| - | - | - | - | - |',
      '',
      '## Read-Only Explanation',
      run.explanationText || 'No explanation recorded.',
      '',
    ].join('\n');
    downloadBlob(md, `${alert.id}-verity-report.md`, 'text/markdown');
  };

  const handleExportCsv = () => {
    const header = 'id,round,action,relationship,sourceFile,sourceRow';
    const rows = run.evidenceCollected.map((e) =>
      [e.id, e.round, e.action, e.relationship, e.sourceFile, e.sourceRow]
        .map((v) => `"${String(v).replace(/"/g, '""')}"`)
        .join(','),
    );
    downloadBlob([header, ...rows].join('\n') + '\n', `${alert.id}-evidence.csv`, 'text/csv');
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#383137] bg-[#201D21] px-4 py-3">
        <div className="text-xs">
          <span className="text-[#77716F]">Case Report: </span>
          <span className="font-mono font-semibold text-[#E8E1DA]">{alert.id}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleExportMarkdown}
            className="flex items-center gap-1.5 rounded border border-[#383137] bg-[#171519] px-3 py-1.5 text-xs font-medium text-[#E8E1DA] hover:border-[#A85D35] cursor-pointer"
          >
            <FileText className="h-3.5 w-3.5 text-[#A85D35]" />
            Export Markdown
          </button>
          <button
            onClick={handleExportCsv}
            className="flex items-center gap-1.5 rounded border border-[#383137] bg-[#171519] px-3 py-1.5 text-xs font-medium text-[#E8E1DA] hover:border-[#A85D35] cursor-pointer"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-[#777451]" />
            Export Evidence CSV
          </button>
          <button
            onClick={handleExportJson}
            className="flex items-center gap-2 rounded border border-[#772B35] bg-[#4B1825] px-3 py-1.5 text-xs font-medium text-[#E8E1DA] hover:bg-[#772B35] cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Export JSON Report
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            1. Observed Alert and Evidence
          </h3>
          <dl className="mt-3 space-y-2 text-xs">
            <div className="flex justify-between">
              <dt className="text-[#77716F]">Alert ID</dt>
              <dd className="font-mono text-[#E8E1DA]">{alert.id}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#77716F]">Dataset</dt>
              <dd className="font-mono text-[#E8E1DA]">{alert.dataset}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#77716F]">Evidence Records Collected</dt>
              <dd className="font-mono text-[#E8E1DA]">
                {run.evidenceCollected.length}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#77716F]">Re-query Rounds Executed</dt>
              <dd className="font-mono text-[#E8E1DA]">{run.currentRound}</dd>
            </div>
          </dl>
        </div>

        <div className="rounded border border-[#772B35]/60 bg-[#201D21] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            2. Classifier Model Output
          </h3>
          <div className="mt-3 flex items-center justify-between">
            <StatusBadge status={run.finalLabel} />
            <StatusBadge status={run.status} />
          </div>
          <div className="mt-3 text-xs text-[#A69B96]">
            Calibrated Confidence:{' '}
            <span className="font-mono text-[#E8E1DA]">
              {run.calibratedConfidence !== null
                ? run.calibratedConfidence.toFixed(2)
                : 'Uncalibrated'}
            </span>
          </div>
        </div>
      </div>

      <div className="rounded border border-[#896343]/60 bg-[#171519] p-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
          3. Read-Only Generated Explanation
        </h3>
        <p className="mt-2 text-xs leading-relaxed text-[#E8E1DA]">
          {run.explanationText}
        </p>
      </div>

      {experiments.length > 0 && (
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            4. Stored Experiment Runs ({experiments.length})
          </h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#383137] text-[#77716F]">
                  <th className="py-1.5 pr-3">Name</th>
                  <th className="py-1.5 pr-3">Condition</th>
                  <th className="py-1.5 pr-3">Status</th>
                  <th className="py-1.5 pr-3">Started</th>
                  <th className="py-1.5 text-right">Export</th>
                </tr>
              </thead>
              <tbody>
                {experiments.map((exp) => (
                  <tr key={exp.experiment_id} className="border-b border-[#383137]/60">
                    <td className="py-2 pr-3 font-mono text-[#E8E1DA]">{exp.name}</td>
                    <td className="py-2 pr-3 font-mono text-[#A69B96]">{exp.condition}</td>
                    <td className="py-2 pr-3 font-mono text-[#777451]">{exp.status}</td>
                    <td className="py-2 pr-3 font-mono text-[#77716F]">
                      {new Date(exp.started_at).toLocaleString()}
                    </td>
                    <td className="py-2 text-right">
                      <button
                        onClick={() =>
                          downloadBlob(
                            JSON.stringify(exp, null, 2),
                            `${exp.name}-${exp.condition}.json`,
                            'application/json',
                          )
                        }
                        className="inline-flex items-center gap-1 rounded border border-[#383137] bg-[#171519] px-2 py-1 font-mono text-[11px] text-[#E8E1DA] hover:border-[#A85D35] cursor-pointer"
                      >
                        <Download className="h-3 w-3" />
                        JSON
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
