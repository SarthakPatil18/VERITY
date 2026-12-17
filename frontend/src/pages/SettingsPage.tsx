import React, { useEffect, useState } from 'react';
import { Database, FlaskConical, Play, RotateCcw } from 'lucide-react';
import {
  createExperiment,
  ingestDataset,
  trainModel,
  type ApiDataset,
  type ApiModel,
  type HealthResponse,
} from '../api/verityClient';
import type { DatasetEnv, VeritySettings } from '../types/verity';

interface SettingsPageProps {
  settings: VeritySettings;
  onUpdateSettings: (next: VeritySettings) => void;
  onResetSession: () => void;
  backendConnected?: boolean;
  backendHealth?: HealthResponse | null;
  datasets?: ApiDataset[];
  models?: ApiModel[];
  selectedModelId?: string | null;
  onSelectModelId?: (modelId: string) => void;
  onRefreshBackend?: () => Promise<void>;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  settings,
  onUpdateSettings,
  onResetSession,
  backendConnected = false,
  backendHealth = null,
  datasets = [],
  models = [],
  selectedModelId = null,
  onSelectModelId,
  onRefreshBackend,
}) => {
  const [ingestId, setIngestId] = useState('cicids_sample');
  const [ingestPath, setIngestPath] = useState('synthetic.csv');
  const [ingestName, setIngestName] = useState('CICIDS2017');
  const [trainDatasetId, setTrainDatasetId] = useState('');
  const [trainName, setTrainName] = useState('logistic_baseline');
  const [calibration, setCalibration] = useState<'sigmoid' | 'isotonic'>('sigmoid');
  const [expName, setExpName] = useState('bounded-run');
  const [expCondition, setExpCondition] = useState<
    'ml_baseline' | 'investigation_no_requery' | 'investigation_bounded_requery' | 'oracle_retrieval'
  >('investigation_bounded_requery');
  const [expSplit, setExpSplit] = useState<'test' | 'validation'>('test');
  const [expLimit, setExpLimit] = useState<string>('50');
  const [pipelineBusy, setPipelineBusy] = useState<string | null>(null);
  const [pipelineStatus, setPipelineStatus] = useState<{ ok: boolean; msg: string } | null>(null);

  useEffect(() => {
    if (datasets.length > 0 && !trainDatasetId) {
      setTrainDatasetId(datasets[0].dataset_id);
    }
  }, [datasets, trainDatasetId]);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setPipelineBusy('ingest');
    setPipelineStatus(null);
    try {
      const ds = await ingestDataset(ingestId.trim(), {
        relative_path: ingestPath.trim(),
        name: ingestName.trim() || 'CICIDS2017',
      });
      await onRefreshBackend?.();
      setTrainDatasetId(ds.dataset_id);
      setPipelineStatus({
        ok: true,
        msg: `Ingested dataset "${ds.dataset_id}" (${ds.version} · ${ds.split_strategy}).`,
      });
    } catch (err) {
      setPipelineStatus({
        ok: false,
        msg: err instanceof Error ? err.message : 'Dataset ingest failed.',
      });
    } finally {
      setPipelineBusy(null);
    }
  };

  const handleTrain = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!trainDatasetId) return;
    setPipelineBusy('train');
    setPipelineStatus(null);
    try {
      const m = await trainModel({
        dataset_id: trainDatasetId,
        name: trainName.trim() || 'logistic_baseline',
        calibration,
      });
      await onRefreshBackend?.();
      onSelectModelId?.(m.model_id);
      setPipelineStatus({
        ok: true,
        msg: `Trained model "${m.name}" (${m.model_id.slice(0, 8)} · ${m.calibration_method}).`,
      });
    } catch (err) {
      setPipelineStatus({
        ok: false,
        msg: err instanceof Error ? err.message : 'Model training failed.',
      });
    } finally {
      setPipelineBusy(null);
    }
  };

  const handleRunExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    const dsId = trainDatasetId || datasets[0]?.dataset_id;
    const modId = selectedModelId || models[0]?.model_id;
    if (!dsId || !modId) return;
    setPipelineBusy('experiment');
    setPipelineStatus(null);
    try {
      const parsedLimit = expLimit.trim() ? Number(expLimit) : null;
      const exp = await createExperiment({
        name: expName.trim() || `${expCondition}-run`,
        dataset_id: dsId,
        model_id: modId,
        condition: expCondition,
        split: expSplit,
        limit: parsedLimit && Number.isFinite(parsedLimit) ? parsedLimit : null,
      });
      await onRefreshBackend?.();
      setPipelineStatus({
        ok: true,
        msg: `Completed experiment "${exp.name}" (${exp.condition}) — ${exp.status}.`,
      });
    } catch (err) {
      setPipelineStatus({
        ok: false,
        msg: err instanceof Error ? err.message : 'Experiment run failed.',
      });
    } finally {
      setPipelineBusy(null);
    }
  };
  return (
    <div className="max-w-3xl space-y-6">
      <div className="rounded border border-[#383137] bg-[#201D21] p-5 space-y-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
          Investigation and Stopping Policy Parameters
        </h3>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 text-xs">
          <label className="space-y-1.5">
            <span className="block text-[#A69B96]">Dataset Environment</span>
            <select
              value={settings.datasetEnv}
              onChange={(e) =>
                onUpdateSettings({
                  ...settings,
                  datasetEnv: e.target.value as DatasetEnv,
                })
              }
              className="w-full rounded border border-[#383137] bg-[#100F12] px-3 py-2 text-[#E8E1DA] cursor-pointer"
            >
              <option value="CICIDS2017 + LANL">CICIDS2017 + LANL</option>
              <option value="CICIDS2017">CICIDS2017</option>
              <option value="LANL">LANL</option>
            </select>
          </label>

          <label className="space-y-1.5">
            <span className="block text-[#A69B96]">Research Condition</span>
            <select
              value={settings.researchCondition}
              onChange={(e) =>
                onUpdateSettings({
                  ...settings,
                  researchCondition: e.target.value as VeritySettings['researchCondition'],
                })
              }
              className="w-full rounded border border-[#383137] bg-[#100F12] px-3 py-2 text-[#E8E1DA] cursor-pointer"
            >
              <option value="ml_baseline">A. Conventional ML Baseline</option>
              <option value="investigation_no_requery">B. Investigation Without Re-query</option>
              <option value="investigation_bounded_requery">C. Bounded Re-query (Max 2)</option>
              <option value="oracle_retrieval">D. Oracle Retrieval</option>
            </select>
          </label>

          <label className="space-y-1.5">
            <span className="block text-[#A69B96]">
              Classification Threshold ({settings.classificationThreshold.toFixed(2)})
            </span>
            <input
              type="range"
              min="0.50"
              max="0.90"
              step="0.05"
              value={settings.classificationThreshold}
              onChange={(e) =>
                onUpdateSettings({
                  ...settings,
                  classificationThreshold: parseFloat(e.target.value),
                })
              }
              className="w-full accent-[#A85D35] cursor-pointer"
            />
          </label>

          <label className="space-y-1.5">
            <span className="block text-[#A69B96]">
              Uncertainty Band delta ({settings.uncertaintyDelta.toFixed(2)})
            </span>
            <input
              type="range"
              min="0.05"
              max="0.25"
              step="0.05"
              value={settings.uncertaintyDelta}
              onChange={(e) =>
                onUpdateSettings({
                  ...settings,
                  uncertaintyDelta: parseFloat(e.target.value),
                })
              }
              className="w-full accent-[#A85D35] cursor-pointer"
            />
          </label>

          <label className="space-y-1.5">
            <span className="block text-[#A69B96]">
              Maximum Re-query Rounds (Hard Cap: 2)
            </span>
            <input
              type="number"
              min={0}
              max={2}
              value={settings.maxRequeryRounds}
              onChange={(e) =>
                onUpdateSettings({
                  ...settings,
                  maxRequeryRounds: Math.min(2, Math.max(0, Number(e.target.value))),
                })
              }
              className="w-full rounded border border-[#383137] bg-[#100F12] px-3 py-2 font-mono text-[#E8E1DA]"
            />
          </label>

          <label className="space-y-1.5">
            <span className="block text-[#A69B96]">Explanation Provider</span>
            <select
              value={settings.explanationProvider}
              onChange={(e) =>
                onUpdateSettings({
                  ...settings,
                  explanationProvider: e.target.value as 'template' | 'openai_compatible',
                })
              }
              className="w-full rounded border border-[#383137] bg-[#100F12] px-3 py-2 text-[#E8E1DA] cursor-pointer"
            >
              <option value="template">Deterministic Template (Default)</option>
              <option value="openai_compatible">OpenAI-Compatible HTTP</option>
            </select>
          </label>
        </div>
      </div>

      <div className="flex items-center justify-between rounded border border-[#383137] bg-[#201D21] p-4">
        <div className="text-xs">
          <div className="font-medium text-[#E8E1DA]">Session State Controls</div>
          <div className="text-[#77716F]">
            Reset all active investigation runs back to their initial queue state.
          </div>
        </div>
        <button
          onClick={onResetSession}
          className="flex items-center gap-2 rounded border border-[#772B35] bg-[#4B1825] px-4 py-2 text-xs font-medium text-[#E8E1DA] hover:bg-[#772B35] cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset Session
        </button>
      </div>
      <div className="rounded border border-[#383137] bg-[#201D21] p-5 space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
          Backend API &amp; Registered Artifacts (/api/v1)
        </h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs font-mono">
          <div className="rounded border border-[#383137] bg-[#171519] px-3 py-2">
            <div className="text-[#77716F]">API Status</div>
            <div className={backendConnected ? 'text-[#777451]' : 'text-[#A85D35]'}>
              {backendConnected
                ? `ONLINE (v${backendHealth?.version || '0.1.0'})`
                : 'OFFLINE (Local Sample Mode)'}
            </div>
          </div>
          <div className="rounded border border-[#383137] bg-[#171519] px-3 py-2">
            <div className="text-[#77716F]">Database</div>
            <div className="text-[#E8E1DA]">{backendHealth?.database || 'n/a'}</div>
          </div>
          <div className="rounded border border-[#383137] bg-[#171519] px-3 py-2">
            <div className="text-[#77716F]">Datasets / Models</div>
            <div className="text-[#E8E1DA]">
              {datasets.length} dataset{datasets.length === 1 ? '' : 's'} · {models.length}{' '}
              model{models.length === 1 ? '' : 's'}
            </div>
          </div>
        </div>
        {models.length > 0 && onSelectModelId && (
          <label className="block space-y-1.5 text-xs">
            <span className="block text-[#A69B96]">Active Backend Model</span>
            <select
              value={selectedModelId || ''}
              onChange={(e) => onSelectModelId(e.target.value)}
              className="w-full rounded border border-[#383137] bg-[#100F12] px-3 py-2 text-[#E8E1DA] font-mono cursor-pointer"
            >
              {models.map((m) => (
                <option key={m.model_id} value={m.model_id}>
                  {m.name} ({m.version} · {m.calibration_method})
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {/* Pipeline Controls: Ingest -> Train -> Run Experiment */}
      <div className="rounded border border-[#383137] bg-[#201D21] p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
            Pipeline Controls (Ingest · Train · Run Experiment)
          </h3>
          {!backendConnected && (
            <span className="font-mono text-[11px] text-[#A85D35]">
              Connect FastAPI backend on :8741 to enable
            </span>
          )}
        </div>

        {pipelineStatus && (
          <div
            className={`rounded border px-3 py-2 text-xs font-mono ${
              pipelineStatus.ok
                ? 'border-[#777451]/60 bg-[#171519] text-[#777451]'
                : 'border-[#A85D35]/60 bg-[#171519] text-[#A85D35]'
            }`}
          >
            {pipelineStatus.msg}
          </div>
        )}

        <form onSubmit={handleIngest} className="grid grid-cols-1 gap-2 sm:grid-cols-4 text-xs">
          <input
            type="text"
            value={ingestId}
            onChange={(e) => setIngestId(e.target.value)}
            placeholder="Dataset ID"
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
            disabled={!backendConnected || pipelineBusy !== null}
          />
          <input
            type="text"
            value={ingestPath}
            onChange={(e) => setIngestPath(e.target.value)}
            placeholder="Relative CSV path"
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
            disabled={!backendConnected || pipelineBusy !== null}
          />
          <input
            type="text"
            value={ingestName}
            onChange={(e) => setIngestName(e.target.value)}
            placeholder="Display Name"
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 text-[#E8E1DA]"
            disabled={!backendConnected || pipelineBusy !== null}
          />
          <button
            type="submit"
            disabled={!backendConnected || pipelineBusy !== null}
            className="inline-flex items-center justify-center gap-1.5 rounded border border-[#383137] bg-[#171519] px-3 py-1.5 font-mono text-[#E8E1DA] hover:border-[#A85D35] disabled:opacity-50 cursor-pointer"
          >
            <Database className="h-3.5 w-3.5 text-[#A85D35]" />
            {pipelineBusy === 'ingest' ? 'Ingesting…' : 'Ingest Dataset'}
          </button>
        </form>

        <form onSubmit={handleTrain} className="grid grid-cols-1 gap-2 sm:grid-cols-4 text-xs">
          <select
            value={trainDatasetId}
            onChange={(e) => setTrainDatasetId(e.target.value)}
            disabled={!backendConnected || datasets.length === 0 || pipelineBusy !== null}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
          >
            {datasets.length === 0 ? (
              <option value="">No datasets</option>
            ) : (
              datasets.map((d) => (
                <option key={d.dataset_id} value={d.dataset_id}>
                  {d.dataset_id} ({d.version})
                </option>
              ))
            )}
          </select>
          <input
            type="text"
            value={trainName}
            onChange={(e) => setTrainName(e.target.value)}
            placeholder="Model name"
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
            disabled={!backendConnected || pipelineBusy !== null}
          />
          <select
            value={calibration}
            onChange={(e) => setCalibration(e.target.value as 'sigmoid' | 'isotonic')}
            disabled={!backendConnected || pipelineBusy !== null}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
          >
            <option value="sigmoid">Platt (sigmoid)</option>
            <option value="isotonic">Isotonic</option>
          </select>
          <button
            type="submit"
            disabled={!backendConnected || datasets.length === 0 || pipelineBusy !== null}
            className="inline-flex items-center justify-center gap-1.5 rounded border border-[#383137] bg-[#171519] px-3 py-1.5 font-mono text-[#E8E1DA] hover:border-[#A85D35] disabled:opacity-50 cursor-pointer"
          >
            <FlaskConical className="h-3.5 w-3.5 text-[#777451]" />
            {pipelineBusy === 'train' ? 'Training…' : 'Train Model'}
          </button>
        </form>

        <form onSubmit={handleRunExperiment} className="grid grid-cols-1 gap-2 sm:grid-cols-5 text-xs">
          <input
            type="text"
            value={expName}
            onChange={(e) => setExpName(e.target.value)}
            placeholder="Experiment name"
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
            disabled={!backendConnected || pipelineBusy !== null}
          />
          <select
            value={expCondition}
            onChange={(e) =>
              setExpCondition(
                e.target.value as
                  | 'ml_baseline'
                  | 'investigation_no_requery'
                  | 'investigation_bounded_requery'
                  | 'oracle_retrieval',
              )
            }
            disabled={!backendConnected || pipelineBusy !== null}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
          >
            <option value="ml_baseline">A. ml_baseline</option>
            <option value="investigation_no_requery">B. no_requery</option>
            <option value="investigation_bounded_requery">C. bounded_requery</option>
            <option value="oracle_retrieval">D. oracle_retrieval</option>
          </select>
          <select
            value={expSplit}
            onChange={(e) => setExpSplit(e.target.value as 'test' | 'validation')}
            disabled={!backendConnected || pipelineBusy !== null}
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
          >
            <option value="test">test split</option>
            <option value="validation">validation split</option>
          </select>
          <input
            type="number"
            min={1}
            max={100000}
            value={expLimit}
            onChange={(e) => setExpLimit(e.target.value)}
            placeholder="Limit"
            className="rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[#E8E1DA]"
            disabled={!backendConnected || pipelineBusy !== null}
          />
          <button
            type="submit"
            disabled={
              !backendConnected ||
              datasets.length === 0 ||
              models.length === 0 ||
              pipelineBusy !== null
            }
            className="inline-flex items-center justify-center gap-1.5 rounded bg-[#A85D35] px-3 py-1.5 font-mono font-semibold text-[#171519] hover:bg-[#b86d45] disabled:opacity-50 cursor-pointer"
          >
            <Play className="h-3.5 w-3.5" />
            {pipelineBusy === 'experiment' ? 'Running…' : 'Run Experiment'}
          </button>
        </form>
      </div>
    </div>
  );
};
