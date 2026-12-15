import React, { useState } from 'react';
import type { AlertRecord, EvidenceItem, InvestigationRunState } from '../types/verity';
import { EntityRelationshipGraph } from '../components/InteractiveCharts';

interface EvidenceExplorerPageProps {
  alert: AlertRecord;
  run: InvestigationRunState;
}

export const EvidenceExplorerPage: React.FC<EvidenceExplorerPageProps> = ({
  alert,
  run,
}) => {
  const evidence = run.evidenceCollected;
  const [selected, setSelected] = useState<EvidenceItem | null>(
    evidence[0] || null
  );

  const activeItem =
    evidence.find((e) => e.id === selected?.id) || evidence[0] || null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#383137] bg-[#201D21] px-4 py-3 text-xs">
        <div>
          <span className="text-[#77716F]">Active Case: </span>
          <span className="font-mono font-semibold text-[#E8E1DA]">{alert.id}</span>
          <span className="ml-3 text-[#77716F]">
            Evidence Records:{' '}
            <span className="font-mono text-[#E8E1DA]">{evidence.length}</span>
          </span>
        </div>
        <span className="font-mono text-[11px] text-[#A69B96]">
          Every record is traceable to source file and row index
        </span>
      </div>

      {/* Interactive Relationship Graph */}
      <EntityRelationshipGraph
        evidence={evidence}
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
                {evidence.map((ev) => {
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
