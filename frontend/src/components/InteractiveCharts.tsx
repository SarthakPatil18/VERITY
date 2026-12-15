import React, { useState } from 'react';
import type { EvidenceItem, FeatureContribution } from '../types/verity';

/* 1. Interactive Multi-Series Telemetry Timeline Chart */
interface TelemetryPoint {
  window: string;
  alerts: number;
  finalized: number;
  requery: number;
  review: number;
  meanLatencyMs: number;
}

export const TelemetryTimelineChart: React.FC<{ data: TelemetryPoint[] }> = ({
  data,
}) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const w = 560;
  const h = 210;
  const padL = 36;
  const padR = 16;
  const padT = 18;
  const padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const maxVal = Math.max(...data.map((d) => d.alerts), 36);

  const xFor = (i: number) => padL + (i / Math.max(data.length - 1, 1)) * plotW;
  const yFor = (v: number) => padT + plotH - (v / maxVal) * plotH;

  const toPath = (vals: number[]) =>
    vals
      .map((v, i) => `${i === 0 ? 'M' : 'L'} ${xFor(i).toFixed(1)} ${yFor(v).toFixed(1)}`)
      .join(' ');

  const alertsPath = toPath(data.map((d) => d.alerts));
  const areaPath = `${alertsPath} L ${xFor(data.length - 1).toFixed(1)} ${(
    padT + plotH
  ).toFixed(1)} L ${xFor(0).toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;
  const finalizedPath = toPath(data.map((d) => d.finalized));
  const requeryPath = toPath(data.map((d) => d.requery));

  const active = hoverIdx !== null ? data[hoverIdx] : null;

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full overflow-visible">
        <defs>
          <linearGradient id="alertsFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#772B35" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#772B35" stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = padT + plotH * (1 - t);
          return (
            <g key={t}>
              <line
                x1={padL}
                x2={w - padR}
                y1={y}
                y2={y}
                stroke="#383137"
                strokeDasharray="3 3"
                strokeWidth="1"
              />
              <text
                x={padL - 8}
                y={y + 3}
                textAnchor="end"
                className="fill-[#77716F] font-mono text-[10px]"
              >
                {Math.round(maxVal * t)}
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="url(#alertsFill)" />
        <path d={alertsPath} fill="none" stroke="#A34A48" strokeWidth="2" />
        <path d={finalizedPath} fill="none" stroke="#777451" strokeWidth="2" />
        <path d={requeryPath} fill="none" stroke="#A85D35" strokeWidth="2" strokeDasharray="4 3" />

        {data.map((d, i) => {
          const x = xFor(i);
          const isHover = hoverIdx === i;
          return (
            <g
              key={d.window}
              className="cursor-pointer"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
            >
              {isHover && (
                <line
                  x1={x}
                  x2={x}
                  y1={padT}
                  y2={padT + plotH}
                  stroke="#A85D35"
                  strokeWidth="1"
                />
              )}
              <circle
                cx={x}
                cy={yFor(d.alerts)}
                r={isHover ? 5 : 3}
                fill="#A34A48"
                stroke="#100F12"
                strokeWidth="1.5"
              />
              <circle
                cx={x}
                cy={yFor(d.finalized)}
                r={isHover ? 4.5 : 2.5}
                fill="#777451"
              />
              <circle
                cx={x}
                cy={yFor(d.requery)}
                r={isHover ? 4.5 : 2.5}
                fill="#A85D35"
              />
              <text
                x={x}
                y={h - 6}
                textAnchor="middle"
                className="fill-[#77716F] font-mono text-[10px]"
              >
                {d.window}
              </text>
              <rect
                x={x - plotW / data.length / 2}
                y={padT}
                width={plotW / data.length}
                height={plotH}
                fill="transparent"
              />
            </g>
          );
        })}
      </svg>

      {active && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded border border-[#A85D35]/60 bg-[#171519] px-3 py-1.5 font-mono text-[11px]">
          <span className="text-[#E8E1DA]">Window {active.window}</span>
          <span className="text-[#A34A48]">Alerts: {active.alerts}</span>
          <span className="text-[#777451]">Finalized: {active.finalized}</span>
          <span className="text-[#A85D35]">Re-queried: {active.requery}</span>
          <span className="text-[#A69B96]">Latency: {active.meanLatencyMs} ms</span>
        </div>
      )}
    </div>
  );
};

/* 2. Interactive Donut Chart */
interface DonutSegment {
  label: string;
  value: number;
  color: string;
}

export const InteractiveDonutChart: React.FC<{
  segments: DonutSegment[];
  centerLabel: string;
  onSelectSegment?: (label: string) => void;
}> = ({ segments, centerLabel, onSelectSegment }) => {
  const [hovered, setHovered] = useState<string | null>(null);
  const total = segments.reduce((acc, s) => acc + s.value, 0) || 1;
  const r = 46;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const activeSeg = segments.find((s) => s.label === hovered);

  return (
    <div className="flex items-center gap-5">
      <div className="relative h-32 w-32 shrink-0">
        <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
          {segments.map((seg) => {
            const frac = seg.value / total;
            const dash = frac * circ;
            const currentOffset = offset;
            offset += dash;
            const isHover = hovered === seg.label;
            return (
              <circle
                key={seg.label}
                cx="60"
                cy="60"
                r={r}
                fill="transparent"
                stroke={seg.color}
                strokeWidth={isHover ? 16 : 12}
                strokeDasharray={`${dash} ${circ - dash}`}
                strokeDashoffset={-currentOffset}
                className="cursor-pointer transition-all duration-150"
                onMouseEnter={() => setHovered(seg.label)}
                onMouseLeave={() => setHovered(null)}
                onClick={() => onSelectSegment && onSelectSegment(seg.label)}
              />
            );
          })}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <div className="font-mono text-base font-semibold text-[#E8E1DA]">
            {activeSeg ? activeSeg.value : total}
          </div>
          <div className="text-[10px] uppercase tracking-wider text-[#77716F]">
            {activeSeg ? activeSeg.label : centerLabel}
          </div>
        </div>
      </div>

      <div className="flex-1 space-y-1.5 text-xs">
        {segments.map((seg) => (
          <button
            key={seg.label}
            onMouseEnter={() => setHovered(seg.label)}
            onMouseLeave={() => setHovered(null)}
            onClick={() => onSelectSegment && onSelectSegment(seg.label)}
            className={`flex w-full items-center justify-between rounded px-2 py-1 text-left transition-colors cursor-pointer ${
              hovered === seg.label ? 'bg-[#292329]' : 'hover:bg-[#171519]'
            }`}
          >
            <div className="flex items-center gap-2">
              <span
                className="h-2.5 w-2.5 rounded-xs"
                style={{ backgroundColor: seg.color }}
              />
              <span className="text-[#E8E1DA]">{seg.label}</span>
            </div>
            <span className="font-mono text-[#A69B96]">{seg.value}</span>
          </button>
        ))}
      </div>
    </div>
  );
};

/* 3. Interactive Uncertainty Band & Confidence Gauge */
export const UncertaintyBandGauge: React.FC<{
  confidence: number | null;
  threshold: number;
  delta: number;
}> = ({ confidence, threshold, delta }) => {
  const low = Math.max(0, threshold - delta);
  const high = Math.min(1, threshold + delta);

  return (
    <div className="rounded border border-[#383137] bg-[#171519] p-3">
      <div className="mb-2 flex items-center justify-between font-mono text-[11px]">
        <span className="text-[#77716F]">Uncertainty Window</span>
        <span className="text-[#A85D35]">
          [{low.toFixed(2)}, {high.toFixed(2)}]
        </span>
      </div>
      <div className="relative h-5 w-full rounded bg-[#100F12] border border-[#383137]">
        {/* Uncertainty Zone */}
        <div
          className="absolute top-0 bottom-0 bg-[#A85D35]/25 border-x border-[#A85D35]/60"
          style={{
            left: `${low * 100}%`,
            width: `${(high - low) * 100}%`,
          }}
        />
        {/* Decision Threshold Line */}
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-[#E8E1DA]/70"
          style={{ left: `${threshold * 100}%` }}
          title={`Threshold ${threshold.toFixed(2)}`}
        />
        {/* Current Confidence Marker */}
        {confidence !== null && (
          <div
            className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[#E8E1DA] bg-[#A34A48] transition-all duration-300"
            style={{ left: `${confidence * 100}%` }}
            title={`Calibrated confidence: ${confidence.toFixed(2)}`}
          />
        )}
      </div>
      <div className="mt-1.5 flex justify-between font-mono text-[10px] text-[#77716F]">
        <span>0.00</span>
        <span>Threshold {threshold.toFixed(2)}</span>
        <span>1.00</span>
      </div>
    </div>
  );
};

/* 4. Interactive Feature Contribution Chart */
export const FeatureContributionChart: React.FC<{
  contributions: FeatureContribution[];
}> = ({ contributions }) => {
  const [hovered, setHovered] = useState<string | null>(null);
  const maxAbs = Math.max(...contributions.map((c) => Math.abs(c.contribution)), 0.1);

  return (
    <div className="space-y-2">
      {contributions.map((c) => {
        const pct = (Math.abs(c.contribution) / maxAbs) * 100;
        const pos = c.contribution >= 0;
        const isHover = hovered === c.feature;
        return (
          <div
            key={c.feature}
            onMouseEnter={() => setHovered(c.feature)}
            onMouseLeave={() => setHovered(null)}
            className={`rounded border px-2.5 py-1.5 text-xs transition-colors ${
              isHover
                ? 'border-[#A85D35] bg-[#292329]'
                : 'border-[#383137]/70 bg-[#171519]'
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="font-medium text-[#E8E1DA]">{c.feature}</span>
              <span className="font-mono text-[11px] text-[#A69B96]">
                val: {String(c.value)} | {pos ? '+' : ''}
                {c.contribution.toFixed(2)}
              </span>
            </div>
            <div className="mt-1.5 h-1.5 w-full rounded bg-[#100F12]">
              <div
                className="h-full rounded transition-all"
                style={{
                  width: `${pct}%`,
                  backgroundColor: pos ? '#A34A48' : '#777451',
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
};

/* 5. Interactive Entity Relationship Graph (Evidence Explorer) */
export const EntityRelationshipGraph: React.FC<{
  evidence: EvidenceItem[];
  selectedId: string | null;
  onSelectEvidence: (item: EvidenceItem) => void;
}> = ({ evidence, selectedId, onSelectEvidence }) => {
  const [hoverId, setHoverId] = useState<string | null>(null);

  const entities = Array.from(
    new Set(evidence.flatMap((e) => [e.sourceIp, e.destinationIp]))
  );

  const w = 520;
  const h = 230;
  const posMap: Record<string, { x: number; y: number }> = {};
  entities.forEach((ent, idx) => {
    const angle = (idx / Math.max(entities.length, 1)) * Math.PI * 2 - Math.PI / 2;
    posMap[ent] = {
      x: w / 2 + Math.cos(angle) * 165,
      y: h / 2 + Math.sin(angle) * 76,
    };
  });

  return (
    <div className="rounded border border-[#383137] bg-[#171519] p-3">
      <div className="mb-2 flex items-center justify-between text-[11px]">
        <span className="font-mono uppercase tracking-wider text-[#A69B96]">
          Interactive Entity Relationship Graph
        </span>
        <span className="font-mono text-[#77716F]">
          Click any flow edge to inspect record
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full">
        {evidence.map((ev, i) => {
          const p1 = posMap[ev.sourceIp];
          const p2 = posMap[ev.destinationIp];
          if (!p1 || !p2) return null;
          const isSel = ev.id === selectedId || ev.id === hoverId;
          const midX = (p1.x + p2.x) / 2;
          const midY = (p1.y + p2.y) / 2 - (i % 2 === 0 ? 12 : -12);
          return (
            <g
              key={ev.id}
              className="cursor-pointer"
              onMouseEnter={() => setHoverId(ev.id)}
              onMouseLeave={() => setHoverId(null)}
              onClick={() => onSelectEvidence(ev)}
            >
              <path
                d={`M ${p1.x} ${p1.y} Q ${midX} ${midY} ${p2.x} ${p2.y}`}
                fill="none"
                stroke={isSel ? '#E8E1DA' : ev.round === 0 ? '#A34A48' : '#A85D35'}
                strokeWidth={isSel ? 2.5 : 1.6}
                strokeDasharray={ev.round > 0 ? '4 2' : undefined}
              />
              <circle
                cx={midX}
                cy={midY}
                r={isSel ? 5 : 3.5}
                fill={isSel ? '#E8E1DA' : '#A85D35'}
              />
              {isSel && (
                <text
                  x={midX}
                  y={midY - 8}
                  textAnchor="middle"
                  className="fill-[#E8E1DA] font-mono text-[10px]"
                >
                  {ev.id} (R{ev.round})
                </text>
              )}
            </g>
          );
        })}

        {entities.map((ent) => {
          const p = posMap[ent];
          return (
            <g key={ent}>
              <rect
                x={p.x - 52}
                y={p.y - 12}
                width="104"
                height="24"
                rx="4"
                fill="#201D21"
                stroke="#55533B"
                strokeWidth="1.2"
              />
              <text
                x={p.x}
                y={p.y + 3}
                textAnchor="middle"
                className="fill-[#E8E1DA] font-mono text-[10px]"
              >
                {ent}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};

/* 6. Interactive Calibration Reliability Curve */
export const CalibrationReliabilityChart: React.FC<{
  points: { bin: number; empirical: number; count: number }[];
}> = ({ points }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [pinnedIdx, setPinnedIdx] = useState<number | null>(null);
  const w = 360;
  const h = 210;
  const pad = 34;
  const pw = w - pad * 2;
  const ph = h - pad * 2;
  const xFor = (v: number) => pad + v * pw;
  const yFor = (v: number) => pad + ph - v * ph;

  const linePath = points
    .map(
      (p, i) =>
        `${i === 0 ? 'M' : 'L'} ${xFor(p.bin).toFixed(1)} ${yFor(p.empirical).toFixed(1)}`
    )
    .join(' ');

  const activeIdx = hoverIdx ?? pinnedIdx ?? Math.floor(points.length / 2);
  const activePoint = points[activeIdx] || points[0];

  return (
    <div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full">
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line
              x1={pad}
              y1={yFor(t)}
              x2={pad + pw}
              y2={yFor(t)}
              stroke="#383137"
              strokeDasharray="2 3"
              strokeOpacity="0.6"
            />
            <text
              x={pad - 6}
              y={yFor(t) + 3}
              textAnchor="end"
              className="fill-[#77716F] font-mono text-[9px]"
            >
              {t.toFixed(1)}
            </text>
          </g>
        ))}

        <line
          x1={pad}
          y1={pad + ph}
          x2={pad + pw}
          y2={pad}
          stroke="#55533B"
          strokeDasharray="4 4"
        />
        <line x1={pad} y1={pad + ph} x2={pad + pw} y2={pad + ph} stroke="#383137" />
        <line x1={pad} y1={pad} x2={pad} y2={pad + ph} stroke="#383137" />

        <path d={linePath} fill="none" stroke="#A85D35" strokeWidth="2.2" />

        {points.map((p, i) => {
          const isH = activeIdx === i;
          return (
            <g
              key={p.bin}
              className="cursor-pointer"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              onClick={() => setPinnedIdx(pinnedIdx === i ? null : i)}
            >
              <circle cx={xFor(p.bin)} cy={yFor(p.empirical)} r={12} fill="transparent" />
              <circle
                cx={xFor(p.bin)}
                cy={yFor(p.empirical)}
                r={isH ? 6 : 4}
                fill={isH ? '#E8E1DA' : '#A34A48'}
                stroke="#100F12"
                strokeWidth="1.5"
              />
            </g>
          );
        })}

        <text x={w / 2} y={h - 6} textAnchor="middle" className="fill-[#77716F] font-mono text-[10px]">
          Mean Predicted Probability (hover or click bin)
        </text>
      </svg>

      {activePoint && (
        <div className="mt-1 flex items-center justify-between rounded border border-[#383137] bg-[#171519] px-2.5 py-1 font-mono text-[11px] text-[#E8E1DA]">
          <span>
            Bin {activePoint.bin.toFixed(1)} → Empirical {activePoint.empirical.toFixed(2)}
          </span>
          <span className="text-[#A69B96]">
            Δ {Math.abs(activePoint.bin - activePoint.empirical).toFixed(3)} · n={activePoint.count}
          </span>
        </div>
      )}
    </div>
  );
};

/* 7. Interactive Insertion vs Deletion Faithfulness Chart */
export const FidelityCurvesChart: React.FC<{
  points: { k: number; insertion: number; deletion: number }[];
}> = ({ points }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [pinnedIdx, setPinnedIdx] = useState<number | null>(null);
  const w = 360;
  const h = 210;
  const pad = 34;
  const pw = w - pad * 2;
  const ph = h - pad * 2;
  const maxK = Math.max(...points.map((p) => p.k), 1);

  const xFor = (k: number) => pad + (k / maxK) * pw;
  const yFor = (v: number) => pad + ph - v * ph;

  const insPath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xFor(p.k).toFixed(1)} ${yFor(p.insertion).toFixed(1)}`)
    .join(' ');
  const delPath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xFor(p.k).toFixed(1)} ${yFor(p.deletion).toFixed(1)}`)
    .join(' ');

  const activeIdx = hoverIdx ?? pinnedIdx ?? Math.min(2, points.length - 1);
  const activePoint = points[activeIdx] || points[0];

  return (
    <div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full">
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line
              x1={pad}
              y1={yFor(t)}
              x2={pad + pw}
              y2={yFor(t)}
              stroke="#383137"
              strokeDasharray="2 3"
              strokeOpacity="0.6"
            />
            <text
              x={pad - 6}
              y={yFor(t) + 3}
              textAnchor="end"
              className="fill-[#77716F] font-mono text-[9px]"
            >
              {t.toFixed(1)}
            </text>
          </g>
        ))}

        <line x1={pad} y1={pad + ph} x2={pad + pw} y2={pad + ph} stroke="#383137" />
        <line x1={pad} y1={pad} x2={pad} y2={pad + ph} stroke="#383137" />
        <path d={insPath} fill="none" stroke="#777451" strokeWidth="2.2" />
        <path d={delPath} fill="none" stroke="#A34A48" strokeWidth="2.2" />
        {points.map((p, i) => {
          const isH = activeIdx === i;
          return (
            <g
              key={p.k}
              className="cursor-pointer"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              onClick={() => setPinnedIdx(pinnedIdx === i ? null : i)}
            >
              <line
                x1={xFor(p.k)}
                x2={xFor(p.k)}
                y1={pad}
                y2={pad + ph}
                stroke={isH ? '#A85D35' : 'transparent'}
                strokeDasharray="2 2"
              />
              <circle cx={xFor(p.k)} cy={yFor(p.insertion)} r={11} fill="transparent" />
              <circle cx={xFor(p.k)} cy={yFor(p.insertion)} r={isH ? 5.5 : 3.5} fill="#777451" />
              <circle cx={xFor(p.k)} cy={yFor(p.deletion)} r={isH ? 5.5 : 3.5} fill="#A34A48" />
            </g>
          );
        })}
        <text x={w / 2} y={h - 6} textAnchor="middle" className="fill-[#77716F] font-mono text-[10px]">
          Top-k Cited Features Added / Removed (hover or click k)
        </text>
      </svg>

      {activePoint && (
        <div className="mt-1 flex items-center justify-between rounded border border-[#383137] bg-[#171519] px-2.5 py-1 font-mono text-[11px] text-[#E8E1DA]">
          <span>
            k={activePoint.k}: Ins {activePoint.insertion.toFixed(2)} | Del{' '}
            {activePoint.deletion.toFixed(2)}
          </span>
          <span className="text-[#777451]">
            Spread {(activePoint.insertion - activePoint.deletion).toFixed(2)}
          </span>
        </div>
      )}
    </div>
  );
};
