import React, { useEffect, useMemo, useState } from 'react';
import { Activity, GitCompare, Pause, Play } from 'lucide-react';
import {
  compareExperiments,
  type ApiExperiment,
  type ApiExperimentCompareResponse,
} from '../api/verityClient';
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

interface ConditionRow {
  id: string;
  name: string;
  macroF1: number;
  fpr: number;
  fnr: number;
  brier: number;
  latencyMs: number;
  p95LatencyMs: number;
  requeries: string;
  fidelityGap: number;
  matrix: { tn: number; fp: number; fn: number; tp: number };
  calOffset: number;
  fidBoost: number;
  reliabilityBins?: { bin: number; empirical: number; count: number }[];
}

const CONDITIONS: ConditionRow[] = [
  {
    id: 'A',
    name: 'A. ML Baseline',
    macroF1: 0.84,
    fpr: 0.042,
    fnr: 0.112,
    brier: 0.091,
    latencyMs: 18,
    p95LatencyMs: 29,
    requeries: '0.0',
    fidelityGap: -0.118,
    matrix: { tn: 406, fp: 18, fn: 23, tp: 183 },
    calOffset: -0.04,
    fidBoost: -0.04,
  },
  {
    id: 'B',
    name: 'B. No Re-query',
    macroF1: 0.84,
    fpr: 0.039,
    fnr: 0.107,
    brier: 0.088,
    latencyMs: 44,
    p95LatencyMs: 68,
    requeries: '0.0',
    fidelityGap: -0.132,
    matrix: { tn: 408, fp: 16, fn: 22, tp: 184 },
    calOffset: -0.025,
    fidBoost: -0.02,
  },
  {
    id: 'C',
    name: 'C. Bounded Re-query (Max 2)',
    macroF1: 0.88,
    fpr: 0.028,
    fnr: 0.082,
    brier: 0.074,
    latencyMs: 112,
    p95LatencyMs: 164,
    requeries: '1.3',
    fidelityGap: -0.163,
    matrix: { tn: 412, fp: 12, fn: 17, tp: 189 },
    calOffset: 0.0,
    fidBoost: 0.0,
  },
  {
    id: 'D',
    name: 'D. Oracle Retrieval',
    macroF1: 0.90,
    fpr: 0.024,
    fnr: 0.068,
    brier: 0.069,
    latencyMs: 145,
    p95LatencyMs: 212,
    requeries: 'N/A',
    fidelityGap: -0.184,
    matrix: { tn: 414, fp: 10, fn: 14, tp: 192 },
    calOffset: 0.012,
    fidBoost: 0.03,
  },
];

const CONDITION_LABELS: Record<string, { id: string; name: string }> = {
  ml_baseline: { id: 'A', name: 'A. ML Baseline' },
  investigation_no_requery: { id: 'B', name: 'B. No Re-query' },
  investigation_bounded_requery: { id: 'C', name: 'C. Bounded Re-query (Max 2)' },
  oracle_retrieval: { id: 'D', name: 'D. Oracle Retrieval' },
};

function buildConditionRows(experiments: ApiExperiment[]): {
  rows: ConditionRow[];
  isLive: boolean;
} {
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
    const faith = m.faithfulness;
    const cm = cls?.confusion_matrix as Record<string, unknown> | undefined;
    const rawBins = Array.isArray(cal?.reliability_bins)
      ? (cal.reliability_bins as Array<Record<string, unknown>>)
      : [];
    const reliabilityBins =
      rawBins.length > 0
        ? rawBins
            .filter(
              (b) =>
                typeof b.mean_predicted === 'number' &&
                typeof b.fraction_positive === 'number' &&
                typeof b.count === 'number',
            )
            .map((b) => ({
              bin: Number((b.mean_predicted as number).toFixed(3)),
              empirical: Number((b.fraction_positive as number).toFixed(3)),
              count: Number(b.count),
            }))
        : undefined;
    return {
      ...fallback,
      id: meta.id,
      name: meta.name,
      macroF1: typeof cls?.macro_f1 === 'number' ? cls.macro_f1 : fallback.macroF1,
      fpr:
        typeof cls?.false_positive_rate === 'number'
          ? cls.false_positive_rate
          : fallback.fpr,
      fnr:
        typeof cls?.false_negative_rate === 'number'
          ? cls.false_negative_rate
          : fallback.fnr,
      brier:
        typeof cal?.brier_score_calibrated === 'number'
          ? cal.brier_score_calibrated
          : fallback.brier,
      latencyMs:
        typeof inv?.mean_latency_ms === 'number'
          ? Math.round(inv.mean_latency_ms)
          : fallback.latencyMs,
      p95LatencyMs:
        typeof inv?.p95_latency_ms === 'number'
          ? Math.round(inv.p95_latency_ms)
          : fallback.p95LatencyMs,
      fidelityGap:
        typeof faith?.mean_fidelity_gap === 'number'
          ? faith.mean_fidelity_gap
          : fallback.fidelityGap,
      requeries:
        condKey === 'oracle_retrieval'
          ? 'N/A'
          : typeof inv?.mean_requery_rounds === 'number'
            ? inv.mean_requery_rounds.toFixed(1)
            : fallback.requeries,
      matrix:
        cm &&
        typeof cm.tn === 'number' &&
        typeof cm.fp === 'number' &&
        typeof cm.fn === 'number' &&
        typeof cm.tp === 'number'
          ? { tn: cm.tn, fp: cm.fp, fn: cm.fn, tp: cm.tp }
          : fallback.matrix,
      reliabilityBins,
    };
  });
  return { rows, isLive: true };
}

export const AnalyticsPage: React.FC<AnalyticsPageProps> = ({
  settings,
  experiments = [],
}) => {
  const { rows: baseRows, isLive } = useMemo(
    () => buildConditionRows(experiments),
    [experiments]
  );
  const [selectedCondition, setSelectedCondition] = useState<string>('C');
  const [livePulse, setLivePulse] = useState<boolean>(!isLive);
  const [pulseTick, setPulseTick] = useState<number>(0);
  const [baselineExpId, setBaselineExpId] = useState<string>('');
  const [candidateExpId, setCandidateExpId] = useState<string>('');
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [compareResult, setCompareResult] = useState<ApiExperimentCompareResponse | null>(null);

  useEffect(() => {
    if (experiments.length >= 2) {
      if (!baselineExpId) setBaselineExpId(experiments[experiments.length - 1].experiment_id);
      if (!candidateExpId) setCandidateExpId(experiments[0].experiment_id);
    }
  }, [experiments, baselineExpId, candidateExpId]);

  const handleCompare = async () => {
    if (!baselineExpId || !candidateExpId) return;
    setCompareLoading(true);
    setCompareError(null);
    try {
      const res = await compareExperiments({
        baseline_experiment_id: baselineExpId,
        candidate_experiment_id: candidateExpId,
      });
      setCompareResult(res);
    } catch (err) {
      setCompareError(err instanceof Error ? err.message : 'Comparison failed.');
    } finally {
      setCompareLoading(false);
    }
  };

  useEffect(() => {
    if (!livePulse || isLive) return;
    const timer = window.setInterval(() => {
      setPulseTick((t) => (t + 1) % 6);
    }, 2600);
    return () => window.clearInterval(timer);
  }, [isLive, livePulse]);

  const conditionRows = useMemo(() => {
    if (isLive || !livePulse) return baseRows;
    const delta = [0, 2, -1, 3, -2, 1][pulseTick] || 0;
    return baseRows.map((c) => ({
      ...c,
      latencyMs: Math.max(8, c.latencyMs + delta),
      p95LatencyMs: Math.max(15, c.p95LatencyMs + delta * 2),
      macroF1: Number(Math.min(0.95, Math.max(0.75, c.macroF1 + delta * 0.002)).toFixed(3)),
    }));
  }, [baseRows, isLive, livePulse, pulseTick]);

  const activeCond =
    conditionRows.find((c) => c.id === selectedCondition) || conditionRows[2];

  const activeCalibrationCurve = useMemo(() => {
    if (activeCond.reliabilityBins && activeCond.reliabilityBins.length > 0) {
      return activeCond.reliabilityBins;
    }
    return CALIBRATION_CURVE.map((pt, idx) => ({
      ...pt,
      empirical: Number(
        Math.min(0.98, Math.max(0.02, pt.empirical + activeCond.calOffset * (1 - idx * 0.12))).toFixed(2)
      ),
    }));
  }, [activeCond.calOffset, activeCond.reliabilityBins]);

  const activeFidelityCurve = useMemo(
    () =>
      FIDELITY_CURVE.map((pt) => ({
        ...pt,
        insertion: Number(Math.min(0.96, Math.max(0.08, pt.insertion + activeCond.fidBoost)).toFixed(2)),
        deletion: Number(Math.min(0.95, Math.max(0.08, pt.deletion - activeCond.fidBoost)).toFixed(2)),
      })),
    [activeCond.fidBoost]
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#55533B]/60 bg-[#171519] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2.5">
          <Activity className="h-3.5 w-3.5 text-[#A85D35]" />
          <span className="font-mono font-semibold text-[#E8E1DA]">
            EVALUATION BENCHMARK SUITE ({settings.datasetEnv})
          </span>
        </div>

        <div className="flex items-center gap-3">
          <span className="text-[#A69B96]">
            {isLive
              ? `Live backend metrics (${experiments.length} stored run${experiments.length === 1 ? '' : 's'})`
              : livePulse
                ? 'Active demo telemetry stream · Click any condition row'
                : 'Paused · Click any condition row to compare'}
          </span>
          {!isLive && (
            <button
              onClick={() => setLivePulse((p) => !p)}
              className="inline-flex items-center gap-1.5 rounded border border-[#383137] bg-[#201D21] px-2.5 py-1 font-mono text-[11px] text-[#E8E1DA] hover:border-[#A85D35] cursor-pointer"
            >
              {livePulse ? (
                <>
                  <Pause className="h-3 w-3 text-[#A85D35]" />
                  Live
                </>
              ) : (
                <>
                  <Play className="h-3 w-3 text-[#777451]" />
                  Resume
                </>
              )}
            </button>
          )}
        </div>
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
                        {c.macroF1.toFixed(3)}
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
            {conditionRows.map((c) => {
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
                      F1 {c.macroF1.toFixed(3)} | {c.latencyMs} ms
                    </span>
                  </div>
                  <div className="mt-1.5 flex gap-2">
                    <div className="h-1.5 flex-1 rounded bg-[#100F12]">
                      <div
                        className="h-full rounded bg-[#777451] transition-all duration-300"
                        style={{ width: `${c.macroF1 * 100}%` }}
                      />
                    </div>
                    <div className="h-1.5 w-28 rounded bg-[#100F12]">
                      <div
                        className="h-full rounded bg-[#A85D35] transition-all duration-300"
                        style={{ width: `${Math.min(100, (c.latencyMs / 160) * 100)}%` }}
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
          <div className="mt-3 grid grid-cols-3 gap-3 text-xs">
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">Macro-F1</div>
              <div className="mt-1 font-mono text-lg text-[#E8E1DA]">
                {activeCond.macroF1.toFixed(3)}
              </div>
            </div>
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">FPR</div>
              <div className="mt-1 font-mono text-lg text-[#E8E1DA]">
                {(activeCond.fpr * 100).toFixed(1)}%
              </div>
            </div>
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">FNR</div>
              <div className="mt-1 font-mono text-lg text-[#E8E1DA]">
                {(activeCond.fnr * 100).toFixed(1)}%
              </div>
            </div>
          </div>
          <div className="mt-3 rounded border border-[#383137] bg-[#171519] p-3 text-xs">
            <div className="mb-2 text-[11px] uppercase text-[#77716F]">
              Confusion Matrix ({activeCond.name})
            </div>
            <div className="grid grid-cols-3 gap-2 text-center font-mono">
              <div />
              <div className="text-[#77716F]">Pred BENIGN</div>
              <div className="text-[#77716F]">Pred MALICIOUS</div>
              <div className="text-left text-[#77716F]">True BENIGN</div>
              <div className="rounded bg-[#55533B]/30 py-1 text-[#E8E1DA]">
                {activeCond.matrix.tn}
              </div>
              <div className="rounded bg-[#772B35]/30 py-1 text-[#E8E1DA]">
                {activeCond.matrix.fp}
              </div>
              <div className="text-left text-[#77716F]">True MALICIOUS</div>
              <div className="rounded bg-[#A85D35]/25 py-1 text-[#E8E1DA]">
                {activeCond.matrix.fn}
              </div>
              <div className="rounded bg-[#55533B]/30 py-1 text-[#E8E1DA]">
                {activeCond.matrix.tp}
              </div>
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
            <CalibrationReliabilityChart points={activeCalibrationCurve} />
          </div>
        </div>

        {/* 3. Explanation Faithfulness */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              3. Explanation Faithfulness (Fidelity Gap = CFI - IFI)
            </h3>
            <span className="font-mono text-[11px] text-[#777451]">
              FG: {activeCond.fidelityGap.toFixed(3)}
            </span>
          </div>
          <div className="mt-2">
            <FidelityCurvesChart points={activeFidelityCurve} />
          </div>
        </div>

        {/* 4. Operational Efficiency */}
        <div className="rounded border border-[#383137] bg-[#201D21] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            4. Operational Efficiency ({activeCond.name})
          </h3>
          <dl className="mt-3 space-y-2 text-xs">
            <div className="flex justify-between rounded border border-[#383137] bg-[#171519] px-3 py-2">
              <dt className="text-[#77716F]">Mean / P95 Latency</dt>
              <dd className="font-mono text-[#E8E1DA]">
                {activeCond.latencyMs} ms / {activeCond.p95LatencyMs} ms
              </dd>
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

      {/* 5. Paired Statistical Comparison */}
      <div className="rounded border border-[#383137] bg-[#201D21] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-[#A85D35]" />
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              5. Paired Statistical Comparison (Exact McNemar &amp; Bootstrap CI)
            </h3>
          </div>
          {experiments.length >= 2 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                value={baselineExpId}
                onChange={(e) => setBaselineExpId(e.target.value)}
                className="rounded border border-[#383137] bg-[#171519] px-2 py-1 font-mono text-[#E8E1DA]"
              >
                {experiments.map((exp) => (
                  <option key={exp.experiment_id} value={exp.experiment_id}>
                    Base: {exp.name} ({exp.condition})
                  </option>
                ))}
              </select>
              <select
                value={candidateExpId}
                onChange={(e) => setCandidateExpId(e.target.value)}
                className="rounded border border-[#383137] bg-[#171519] px-2 py-1 font-mono text-[#E8E1DA]"
              >
                {experiments.map((exp) => (
                  <option key={exp.experiment_id} value={exp.experiment_id}>
                    Cand: {exp.name} ({exp.condition})
                  </option>
                ))}
              </select>
              <button
                onClick={handleCompare}
                disabled={compareLoading || baselineExpId === candidateExpId}
                className="rounded bg-[#A85D35] px-3 py-1 font-mono text-[11px] font-semibold text-[#171519] hover:bg-[#b86d45] disabled:opacity-50 cursor-pointer"
              >
                {compareLoading ? 'Comparing…' : 'Run Comparison'}
              </button>
            </div>
          )}
        </div>

        {experiments.length < 2 ? (
          <p className="mt-3 text-xs text-[#77716F]">
            Run at least two compatible experiments on the same cohort to compute McNemar&apos;s exact test and 95% paired bootstrap confidence intervals.
          </p>
        ) : compareError ? (
          <p className="mt-3 rounded border border-[#A85D35]/50 bg-[#171519] px-3 py-2 text-xs text-[#A85D35]">
            {compareError}
          </p>
        ) : compareResult ? (
          <div className="mt-3 grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">McNemar Strict Accuracy (n={compareResult.n_paired})</div>
              <div className="mt-1 font-mono text-sm text-[#E8E1DA]">
                p = {compareResult.mcnemar_strict_accuracy.p_value?.toFixed(4) ?? 'N/A'}
              </div>
              <div className="mt-1 font-mono text-[11px] text-[#A69B96]">
                Diff: {((compareResult.mcnemar_strict_accuracy.accuracy_diff ?? 0) * 100).toFixed(2)}%
              </div>
            </div>
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">95% Bootstrap CI (Strict Acc)</div>
              <div className="mt-1 font-mono text-sm text-[#E8E1DA]">
                [
                {((compareResult.paired_bootstrap.strict_accuracy_diff.ci_low ?? 0) * 100).toFixed(2)}
                %,{' '}
                {((compareResult.paired_bootstrap.strict_accuracy_diff.ci_high ?? 0) * 100).toFixed(2)}
                %]
              </div>
              <div className="mt-1 font-mono text-[11px] text-[#A69B96]">
                Needs-Review Δ:{' '}
                {((compareResult.paired_bootstrap.needs_review_rate_diff.mean_diff ?? 0) * 100).toFixed(2)}%
              </div>
            </div>
            <div className="rounded border border-[#383137] bg-[#171519] p-3">
              <div className="text-[#77716F]">Mean Latency Diff (95% CI)</div>
              <div className="mt-1 font-mono text-sm text-[#E8E1DA]">
                {compareResult.paired_bootstrap.mean_latency_ms_diff.mean_diff?.toFixed(1) ?? 'N/A'} ms
              </div>
              <div className="mt-1 font-mono text-[11px] text-[#A69B96]">
                [{compareResult.paired_bootstrap.mean_latency_ms_diff.ci_low?.toFixed(1) ?? 'N/A'},{' '}
                {compareResult.paired_bootstrap.mean_latency_ms_diff.ci_high?.toFixed(1) ?? 'N/A'}] ms
              </div>
            </div>
          </div>
        ) : (
          <p className="mt-3 text-xs text-[#77716F]">
            Select two stored runs above and click <span className="font-mono text-[#E8E1DA]">Run Comparison</span>.
          </p>
        )}
      </div>
    </div>
  );
};
