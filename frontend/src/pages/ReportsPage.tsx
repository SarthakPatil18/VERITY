import React from 'react';
import { Download } from 'lucide-react';
import type { AlertRecord, InvestigationRunState } from '../types/verity';
import { StatusBadge } from '../components/StatusBadge';

interface ReportsPageProps {
  alert: AlertRecord;
  run: InvestigationRunState;
}

export const ReportsPage: React.FC<ReportsPageProps> = ({ alert, run }) => {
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

    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${alert.id}-verity-report.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded border border-[#383137] bg-[#201D21] px-4 py-3">
        <div className="text-xs">
          <span className="text-[#77716F]">Case Report: </span>
          <span className="font-mono font-semibold text-[#E8E1DA]">{alert.id}</span>
        </div>
        <button
          onClick={handleExportJson}
          className="flex items-center gap-2 rounded border border-[#772B35] bg-[#4B1825] px-3 py-1.5 text-xs font-medium text-[#E8E1DA] hover:bg-[#772B35] cursor-pointer"
        >
          <Download className="h-3.5 w-3.5" />
          Export JSON Report
        </button>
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
    </div>
  );
};
