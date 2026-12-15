import React, { useMemo, useState } from 'react';
import { ArrowUpDown } from 'lucide-react';
import type { AlertRecord, InvestigationRunState, Severity } from '../types/verity';
import { SeverityBadge, StatusBadge } from '../components/StatusBadge';

interface AlertQueuePageProps {
  alerts: AlertRecord[];
  runs: Record<string, InvestigationRunState>;
  searchQuery: string;
  initialSeverityFilter?: string;
  initialStatusFilter?: string;
  onSelectAlert: (alertId: string) => void;
}

export const AlertQueuePage: React.FC<AlertQueuePageProps> = ({
  alerts,
  runs,
  searchQuery,
  initialSeverityFilter = 'ALL',
  initialStatusFilter = 'ALL',
  onSelectAlert,
}) => {
  const [severityFilter, setSeverityFilter] = useState<string>(initialSeverityFilter);
  const [datasetFilter, setDatasetFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>(initialStatusFilter);
  const [sortAsc, setSortAsc] = useState<boolean>(false);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return alerts
      .filter((a) => {
        const status = runs[a.id]?.status || a.investigationStatus;
        if (severityFilter !== 'ALL' && a.severity !== severityFilter) return false;
        if (datasetFilter !== 'ALL' && a.dataset !== datasetFilter) return false;
        if (statusFilter !== 'ALL' && status !== statusFilter) return false;
        if (
          q &&
          !a.id.toLowerCase().includes(q) &&
          !a.sourceEntity.toLowerCase().includes(q) &&
          !a.eventType.toLowerCase().includes(q)
        ) {
          return false;
        }
        return true;
      })
      .sort((a, b) => {
        const ca = a.calibratedConfidence ?? 0;
        const cb = b.calibratedConfidence ?? 0;
        return sortAsc ? ca - cb : cb - ca;
      });
  }, [alerts, runs, searchQuery, severityFilter, datasetFilter, statusFilter, sortAsc]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#383137] bg-[#201D21] p-3">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <select
            value={datasetFilter}
            onChange={(e) => setDatasetFilter(e.target.value)}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 text-[#E8E1DA] focus:border-[#A85D35] focus:outline-none cursor-pointer"
          >
            <option value="ALL">All Datasets</option>
            <option value="CICIDS2017">CICIDS2017</option>
            <option value="LANL">LANL</option>
          </select>

          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value as Severity | 'ALL')}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 text-[#E8E1DA] focus:border-[#A85D35] focus:outline-none cursor-pointer"
          >
            <option value="ALL">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 text-[#E8E1DA] focus:border-[#A85D35] focus:outline-none cursor-pointer"
          >
            <option value="ALL">All Statuses</option>
            <option value="Pending">Pending</option>
            <option value="FINALIZE">FINALIZE</option>
            <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
          </select>

          {(severityFilter !== 'ALL' ||
            datasetFilter !== 'ALL' ||
            statusFilter !== 'ALL') && (
            <button
              onClick={() => {
                setSeverityFilter('ALL');
                setDatasetFilter('ALL');
                setStatusFilter('ALL');
              }}
              className="rounded border border-[#383137] bg-[#171519] px-2.5 py-1.5 text-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
            >
              Clear Filters
            </button>
          )}
        </div>

        <button
          onClick={() => setSortAsc((prev) => !prev)}
          className="flex items-center gap-1.5 rounded border border-[#383137] bg-[#171519] px-3 py-1.5 text-xs text-[#A69B96] transition-colors hover:border-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
        >
          <ArrowUpDown className="h-3.5 w-3.5" />
          Sort Confidence ({sortAsc ? 'Asc' : 'Desc'})
        </button>
      </div>

      <div className="rounded border border-[#383137] bg-[#201D21]">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#383137] bg-[#171519] text-[11px] uppercase tracking-wider text-[#77716F]">
              <tr>
                <th className="px-4 py-2.5">Alert ID</th>
                <th className="px-4 py-2.5">Dataset</th>
                <th className="px-4 py-2.5">Event Type</th>
                <th className="px-4 py-2.5">Source Entity</th>
                <th className="px-4 py-2.5">Severity</th>
                <th className="px-4 py-2.5">Calibrated Conf.</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#383137]/60">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-[#77716F]">
                    No alerts match the current filter criteria.
                  </td>
                </tr>
              ) : (
                filtered.map((alert) => {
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
                        {alert.isPrimaryCase && (
                          <span className="ml-2 rounded border border-[#A85D35]/60 bg-[#A85D35]/20 px-1.5 py-0.5 text-[10px]">
                            PRIORITY
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#A69B96]">
                        {alert.dataset}
                      </td>
                      <td className="px-4 py-2.5 text-[#E8E1DA]">{alert.eventType}</td>
                      <td className="px-4 py-2.5 font-mono text-[#A69B96]">
                        {alert.sourceEntity}
                      </td>
                      <td className="px-4 py-2.5">
                        <SeverityBadge severity={alert.severity} />
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#E8E1DA]">
                        {conf !== null ? conf.toFixed(2) : 'Uncalibrated'}
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge status={status} />
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#77716F]">
                        {alert.timestamp}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectAlert(alert.id);
                          }}
                          className="rounded border border-[#772B35] bg-[#4B1825]/60 px-2.5 py-1 text-[11px] font-medium text-[#E8E1DA] transition-colors hover:bg-[#772B35] cursor-pointer"
                        >
                          Investigate
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
