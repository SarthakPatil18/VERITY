import React, { useState } from 'react';
import type { ApiExperiment } from '../api/verityClient';
import { CALIBRATION_CURVE, FIDELITY_CURVE } from '../data/sampleData';
import type { VeritySettings } from '../types/verity';
import {
  CalibrationReliabilityChart,
  FidelityCurvesChart,
} from '../components/InteractiveCharts';

interface AnalyticsPageProps {
  settings: VeritySettings;
  experiments?: ApiExperiment[];
}

const CONDITIONS = [
  {
    id: 'A',
    name: 'A. ML Baseline',
    macroF1: 0.84,
    fpr: 0.042,
    brier: 0.091,
    latencyMs: 18,
    requeries: '0.0',
  },
  {
    id: 'B',
    name: 'B. No Re-query',
    macroF1: 0.84,
    fpr: 0.039,
    brier: 0.088,
    latencyMs: 44,
    requeries: '0.0',
  },
  {
    id: 'C',
    name: 'C. Bounded Re-query (Max 2)',
    macroF1: 0.88,
    fpr: 0.028,
    brier: 0.074,
    latencyMs: 112,
    requeries: '1.3',
  },
  {
    id: 'D',
    name: 'D. Oracle Retrieval',
    macroF1: 0.90,
    fpr: 0.024,
    brier: 0.069,
    latencyMs: 145,
    requeries: 'N/A',
  },
];

const CONDITION_LABELS: Record<string, { id: string; name: string }> = {
  ml_baseline: { id: 'A', name: 'A. ML Baseline' },
  investigation_no_requery: { id: 'B', name: 'B. No Re-query' },
  investigation_bounded_requery: { id: 'C', name: 'C. Bounded Re-query (Max 2)' },
  oracle_retrieval: { id: 'D', name: 'D. Oracle Retrieval' },
};

function buildConditionRows(experiments: ApiExperiment[]) {
  const byCondition = new Map<string, ApiExperiment>();
  for (const exp of experiments) {
    if (exp.metrics && !byCondition.has(exp.condition)) {
      byCondition.set(exp.condition, exp);
    }
  }
  if (byCondition.size === 0) return { rows: CONDITIONS, isLive: false };

  const rows = Object.entries(CONDITION_LABELS).map(([condKey, meta], idx) => {
    const exp = byCondition.get(condKey);
    const fallback = CONDITIONS[idx];
    if (!exp || !exp.metrics) return fallback;
    const m = exp.metrics as Record<string, Record<string, unknown> | undefined>;
    const cls = m.classification_finalized;
    const cal = m.calibration;
    const inv = m.investigation;
    return {
      id: meta.id,
      name: meta.name,
      macroF1: typeof cls?.macro_f1 === 'number' ? cls.macro_f1 : fallback.macroF1,
      fpr:
        typeof cls?.false_positive_rate === 'number'
          ? cls.false_positive_rate
          : fallback.fpr,
      brier:
        typeof cal?.brier_score_calibrated === 'number'
          ? cal.brier_score_calibrated
          : fallback.brier,
      latencyMs:
        typeof inv?.mean_latency_ms === 'number'
          ? Math.round(inv.mean_latency_ms)
          : fallback.latencyMs,
      requeries:
        condKey === 'oracle_retrieval'
          ? 'N/A'
          : typeof inv?.mean_requery_rounds === 'number'
            ? inv.mean_requery_rounds.toFixed(1)
            : fallback.requeries,
    };
  });
  return { rows, isLive: true };
}

export const AnalyticsPage: React.FC<AnalyticsPageProps> = ({
  settings,
  experiments = [],
}) => {
  const { rows: conditionRows, isLive } = buildConditionRows(experiments);
  const [selectedCondition, setSelectedCondition] = useState<string>('C');
  const activeCond =
    conditionRows.find((c) => c.id === selectedCondition) || conditionRows[2];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#55533B]/60 bg-[#171519] px-4 py-2.5 text-xs">
        <span className="font-mono font-semibold text-[#E8E1DA]">
          EVALUATION BENCHMARK SUITE ({settings.datasetEnv})
        </span>
        <span className="text-[#A69B96]">
          {isLive
            ? `Live backend metrics (${experiments.length} stored run${experiments.length === 1 ? '' : 's'})`
            : 'Sample benchmark preview — run experiments on the backend to load live metrics'}
        </span>
      </div>

      {/* Condition Comparison Table + Visual Bar Comparison */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="rounded border border-[#383137] bg-[#201D21] xl:col-span-7">
          <div className="border-b border-[#383137] px-4 py-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Research Condition Comparison
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#383137] bg-[#171519] text-[11px] uppercase tracking-wider text-[#77716F]">
                <tr>
                  <th className="px-4 py-2.5">Condition</th>
                  <th className="px-4 py-2.5">Macro-F1</th>
                  <th className="px-4 py-2.5">FPR</th>
                  <th className="px-4 py-2.5">Brier</th>
                  <th className="px-4 py-2.5">Mean Latency</th>
                  <th className="px-4 py-2.5">Re-queries</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#383137]/60 font-mono">
                {conditionRows.map((c) => {
                  const active = c.id === selectedCondition;
                  return (
                    <tr
                      key={c.name}
                      onClick={() => setSelectedCondition(c.id)}
                      className={`cursor-pointer transition-colors ${
                        active ? 'bg-[#4B1825]/35' : 'hover:bg-[#292329]'
                      }`}
                    >
                      <td className="px-4 py-2.5 font-sans font-medium text-[#E8E1DA]">
                        {c.name}
                      </td>
                      <td className="px-4 py-2.5 text-[#E8E1DA]">
                        {c.macroF1.toFixed(2)}
                      </td>
                      <td className="px-4 py-2.5 text-[#A69B96]">
                        {c.fpr.toFixed(3)}
                      </td>
                      <td className="px-4 py-2.5 text-[#A69B96]">
                        {c.brier.toFixed(3)}
                      </td>
                      <td className="px-4 py-2.5 text-[#A69B96]">{c.latencyMs} ms</td>
                      <td className="px-4 py-2.5 text-[#A85D35]">{c.requeries}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Interactive Condition Bar Visual */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4 xl:col-span-5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Macro-F1 vs Latency Trade-off
            </h3>
            <span className="font-mono text-[11px] text-[#A85D35]">
              Active: {activeCond.name}
            </span>
          </div>
          <div className="mt-4 space-y-3">
            {CONDITIONS.map((c) => {
              const active = c.id === selectedCondition;
              return (
                <button
                  key={c.id}
                  onClick={() => setSelectedCondition(c.id)}
                  className={`w-full rounded border p-2 text-left transition-colors cursor-pointer ${
                    active
                      ? 'border-[#A85D35] bg-[#292329]'
                      : 'border-[#383137] bg-[#171519] hover:border-[#55533B]'
                  }`}
                >
                  <div className="flex justify-between text-xs">
                    <span className="text-[#E8E1DA]">{c.name}</span>
                    <span className="font-mono text-[#A69B96]">
                      F1 {c.macroF1.toFixed(2)} | {c.latencyMs} ms
                    </span>
                  </div>
                  <div className="mt-1.5 flex gap-2">
                    <div className="h-1.5 flex-1 rounded bg-[#100F12]">
                      <div
                        className="h-full rounded bg-[#777451]"
                        style={{ width: `${c.macroF1 * 100}%` }}
                      />
                    </div>
                    <div className="h-1.5 w-28 rounded bg-[#100F12]">
                      <div
                        className="h-full rounded bg-[#A85D35]"
                        style={{ width: `${(c.latencyMs / 160) * 100}%` }}
                      />
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* 4 Evaluation Sections with Interactive Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* 1. Classification Performance */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            1. Classification Performance ({activeCond.name})
          </h3>
          <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">Macro-F1</div>
              <div className="mt-1 font-mono text-lg text-[#E8E1DA]">
                {activeCond.macroF1.toFixed(2)}
              </div>
            </div>
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">False-Positive Rate</div>
              <div className="mt-1 font-mono text-lg text-[#E8E1DA]">
                {(activeCond.fpr * 100).toFixed(1)}%
              </div>
            </div>
          </div>
          <div className="mt-3 rounded border border-[#383137] bg-[#171519] p-3 text-xs">
            <div className="mb-2 text-[11px] uppercase text-[#77716F]">
              Confusion Matrix
            </div>
            <div className="grid grid-cols-3 gap-2 text-center font-mono">
              <div />
              <div className="text-[#77716F]">Pred BENIGN</div>
              <div className="text-[#77716F]">Pred MALICIOUS</div>
              <div className="text-left text-[#77716F]">True BENIGN</div>
              <div className="rounded bg-[#55533B]/30 py-1 text-[#E8E1DA]">412</div>
              <div className="rounded bg-[#772B35]/30 py-1 text-[#E8E1DA]">12</div>
              <div className="text-left text-[#77716F]">True MALICIOUS</div>
              <div className="rounded bg-[#A85D35]/25 py-1 text-[#E8E1DA]">19</div>
              <div className="rounded bg-[#55533B]/30 py-1 text-[#E8E1DA]">187</div>
            </div>
          </div>
        </div>

        {/* 2. Confidence Calibration */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              2. Confidence Calibration Curve
            </h3>
            <span className="font-mono text-[11px] text-[#E8E1DA]">
              Brier: {activeCond.brier.toFixed(3)}
            </span>
          </div>
          <div className="mt-2">
            <CalibrationReliabilityChart points={CALIBRATION_CURVE} />
          </div>
        </div>

        {/* 3. Explanation Faithfulness */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              3. Explanation Faithfulness (Fidelity Gap = CFI - IFI)
            </h3>
            <span className="font-mono text-[11px] text-[#777451]">FG: -0.163</span>
          </div>
          <div className="mt-2">
            <FidelityCurvesChart points={FIDELITY_CURVE} />
          </div>
        </div>

        {/* 4. Operational Efficiency */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            4. Operational Efficiency ({activeCond.name})
          </h3>
          <dl className="mt-3 space-y-2 text-xs">
            <div className="flex justify-between rounded border border-[#383137] bg-[#171519] px-3 py-2">
              <dt className="text-[#77716F]">End-to-End Latency (Mean)</dt>
              <dd className="font-mono text-[#E8E1DA]">{activeCond.latencyMs} ms</dd>
            </div>
            <div className="flex justify-between rounded border border-[#383137] bg-[#171519] px-3 py-2">
              <dt className="text-[#77716F]">Mean Re-query Rounds</dt>
              <dd className="font-mono text-[#E8E1DA]">{activeCond.requeries}</dd>
            </div>
            <div className="flex justify-between rounded border border-[#383137] bg-[#171519] px-3 py-2">
              <dt className="text-[#77716F]">Threshold / Band</dt>
              <dd className="font-mono text-[#A85D35]">
                {settings.classificationThreshold.toFixed(2)} +/-{' '}
                {settings.uncertaintyDelta.toFixed(2)}
              </dd>
            </div>
            <div className="flex justify-between rounded border border-[#383137] bg-[#171519] px-3 py-2">
              <dt className="text-[#77716F]">Explanation Provider</dt>
              <dd className="font-mono text-[#E8E1DA]">
                {settings.explanationProvider}
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
};
