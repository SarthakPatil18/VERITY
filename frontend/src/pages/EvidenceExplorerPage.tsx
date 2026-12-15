import React, { useMemo, useState } from 'react';
import { Play, Search } from 'lucide-react';
import type { AlertRecord, EvidenceItem, InvestigationRunState } from '../types/verity';
import { EntityRelationshipGraph } from '../components/InteractiveCharts';

interface EvidenceExplorerPageProps {
  alert: AlertRecord;
  run: InvestigationRunState;
  alerts?: AlertRecord[];
  onSwitchAlert?: (alertId: string) => void;
  onRunInvestigation?: () => void;
}

export const EvidenceExplorerPage: React.FC<EvidenceExplorerPageProps> = ({
  alert,
  run,
  alerts = [],
  onSwitchAlert,
  onRunInvestigation,
}) => {
  const [roundFilter, setRoundFilter] = useState<'ALL' | 0 | 1 | 2>('ALL');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<EvidenceItem | null>(
    run.evidenceCollected[0] || null
  );

  const filteredEvidence = useMemo(() => {
    const q = query.trim().toLowerCase();
    return run.evidenceCollected.filter((ev) => {
      if (roundFilter !== 'ALL' && ev.round !== roundFilter) return false;
      if (!q) return true;
      return (
        ev.id.toLowerCase().includes(q) ||
        ev.action.toLowerCase().includes(q) ||
        ev.relationship.toLowerCase().includes(q) ||
        ev.sourceIp.toLowerCase().includes(q) ||
        ev.destinationIp.toLowerCase().includes(q)
      );
    });
  }, [query, roundFilter, run.evidenceCollected]);

  const activeItem =
    filteredEvidence.find((e) => e.id === selected?.id) ||
    filteredEvidence[0] ||
    null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#383137] bg-[#201D21] px-4 py-3 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          {alerts.length > 0 && onSwitchAlert ? (
            <label className="flex items-center gap-2">
              <span className="text-[#77716F]">Case:</span>
              <select
                value={alert.id}
                onChange={(e) => onSwitchAlert(e.target.value)}
                className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1 font-mono text-xs text-[#E8E1DA] cursor-pointer"
              >
                {alerts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.id} · {a.eventType}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <div>
              <span className="text-[#77716F]">Active Case: </span>
              <span className="font-mono font-semibold text-[#E8E1DA]">{alert.id}</span>
            </div>
          )}

          <span className="text-[#77716F]">
            Records:{' '}
            <span className="font-mono text-[#E8E1DA]">
              {filteredEvidence.length}/{run.evidenceCollected.length}
            </span>
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded border border-[#383137] bg-[#171519] p-0.5 font-mono text-[11px]">
            {(['ALL', 0, 1, 2] as const).map((r) => (
              <button
                key={String(r)}
                onClick={() => setRoundFilter(r)}
                className={`rounded px-2 py-0.5 transition-colors cursor-pointer ${
                  roundFilter === r
                    ? 'bg-[#4B1825] text-[#E8E1DA]'
                    : 'text-[#A69B96] hover:text-[#E8E1DA]'
                }`}
              >
                {r === 'ALL' ? 'All' : `R${r}`}
              </button>
            ))}
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#77716F]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter ID, IP, action..."
              className="w-44 rounded border border-[#383137] bg-[#100F12] py-1 pl-7 pr-2 font-mono text-[11px] text-[#E8E1DA] placeholder-[#77716F]"
            />
          </div>

          {onRunInvestigation && run.status === 'Pending' && (
            <button
              onClick={onRunInvestigation}
              className="inline-flex items-center gap-1.5 rounded border border-[#772B35] bg-[#4B1825] px-2.5 py-1 text-[11px] font-medium text-[#E8E1DA] hover:bg-[#772B35] cursor-pointer"
            >
              <Play className="h-3 w-3" />
              Expand Context
            </button>
          )}
        </div>
      </div>

      {/* Interactive Relationship Graph */}
      <EntityRelationshipGraph
        evidence={filteredEvidence.length > 0 ? filteredEvidence : run.evidenceCollected}
        selectedId={activeItem?.id || null}
        onSelectEvidence={(item) => setSelected(item)}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="rounded border border-[#383137] bg-[#201D21] lg:col-span-7">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#383137] bg-[#171519] text-[11px] uppercase tracking-wider text-[#77716F]">
                <tr>
                  <th className="px-3 py-2.5">Record ID</th>
                  <th className="px-3 py-2.5">Round</th>
                  <th className="px-3 py-2.5">Action</th>
                  <th className="px-3 py-2.5">Relationship</th>
                  <th className="px-3 py-2.5">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#383137]/60">
                {filteredEvidence.map((ev) => {
                  const isSel = activeItem?.id === ev.id;
                  return (
                    <tr
                      key={ev.id}
                      onClick={() => setSelected(ev)}
                      className={`cursor-pointer transition-colors ${
                        isSel ? 'bg-[#4B1825]/35' : 'hover:bg-[#292329]'
                      }`}
                    >
                      <td className="px-3 py-2.5 font-mono font-medium text-[#E8E1DA]">
                        {ev.id}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[#A69B96]">
                        R{ev.round}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[#A85D35]">
                        {ev.action}
                      </td>
                      <td className="px-3 py-2.5 text-[#E8E1DA]">
                        {ev.relationship}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[#77716F]">
                        {ev.timestamp}
                      </td>
                    </tr>
                  );
                })}
                {filteredEvidence.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-3 py-6 text-center text-xs text-[#77716F]">
                      No evidence records match the current filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-4 lg:col-span-5">
          {activeItem ? (
            <div className="rounded border border-[#383137] bg-[#201D21] p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
                Evidence Detail: {activeItem.id}
              </h3>

              <dl className="mt-3 space-y-2 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-[#77716F]">Source File</dt>
                  <dd className="truncate font-mono text-[#E8E1DA]">
                    {activeItem.sourceFile}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#77716F]">Source Row</dt>
                  <dd className="font-mono text-[#E8E1DA]">{activeItem.sourceRow}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#77716F]">Retrieval Round</dt>
                  <dd className="font-mono text-[#E8E1DA]">{activeItem.round}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#77716F]">Flow Path</dt>
                  <dd className="font-mono text-[#E8E1DA]">
                    {activeItem.sourceIp}:{activeItem.sourcePort} to{' '}
                    {activeItem.destinationIp}:{activeItem.destinationPort}
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-[#77716F]">Reason</dt>
                  <dd className="text-right text-[#A69B96]">{activeItem.reason}</dd>
                </div>
              </dl>

              <div className="mt-4 border-t border-[#383137] pt-3">
                <div className="text-[11px] uppercase tracking-wider text-[#77716F]">
                  Flow Features
                </div>
                <dl className="mt-2 space-y-1.5 text-xs">
                  {Object.entries(activeItem.features).map(([k, v]) => (
                    <div key={k} className="flex justify-between">
                      <dt className="text-[#77716F]">{k}</dt>
                      <dd className="font-mono text-[#E8E1DA]">{String(v)}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </div>
          ) : (
            <div className="rounded border border-[#383137] bg-[#201D21] p-4 text-xs text-[#77716F]">
              No evidence selected.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
