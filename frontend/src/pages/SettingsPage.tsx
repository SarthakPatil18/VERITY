import React from 'react';
import { RotateCcw } from 'lucide-react';
import type { DatasetEnv, VeritySettings } from '../types/verity';

interface SettingsPageProps {
  settings: VeritySettings;
  onUpdateSettings: (next: VeritySettings) => void;
  onResetSession: () => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  settings,
  onUpdateSettings,
  onResetSession,
}) => {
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
    </div>
  );
};
