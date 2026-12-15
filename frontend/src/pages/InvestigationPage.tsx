import React, { useState } from 'react';
import { Lock, Play, RefreshCw, ShieldAlert } from 'lucide-react';
import type { AlertRecord, InvestigationRunState, VeritySettings } from '../types/verity';
import { SeverityBadge, StatusBadge } from '../components/StatusBadge';
import {
  FeatureContributionChart,
  UncertaintyBandGauge,
} from '../components/InteractiveCharts';

interface InvestigationPageProps {
  alert: AlertRecord;
  run: InvestigationRunState;
  settings: VeritySettings;
  isRunning: boolean;
  onStartInvestigation: () => void;
  onOpenEvidence: () => void;
}

export const InvestigationPage: React.FC<InvestigationPageProps> = ({
  alert,
  run,
  settings,
  isRunning,
  onStartInvestigation,
  onOpenEvidence,
}) => {
  const [expandedStage, setExpandedStage] = useState<string | null>(null);
  const conf = run.calibratedConfidence ?? alert.calibratedConfidence;
  const uncertaintyActive =
    conf !== null &&
    Math.abs(conf - settings.classificationThreshold) < settings.uncertaintyDelta;

  return (
    <div className="space-y-4">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#383137] bg-[#201D21] px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-sm font-semibold text-[#E8E1DA]">
            {alert.id}
          </span>
          <SeverityBadge severity={alert.severity} />
          <StatusBadge status={run.status} />
          <span className="font-mono text-xs text-[#77716F]">
            Condition: {settings.researchCondition}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={onOpenEvidence}
            className="rounded border border-[#383137] bg-[#171519] px-3 py-1.5 text-xs text-[#A69B96] transition-colors hover:border-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
          >
            Inspect Evidence ({run.evidenceCollected.length})
          </button>

          <button
            onClick={onStartInvestigation}
            disabled={isRunning}
            className="flex items-center gap-2 rounded border border-[#772B35] bg-[#4B1825] px-4 py-1.5 text-xs font-medium text-[#E8E1DA] transition-colors hover:bg-[#772B35] disabled:opacity-50 cursor-pointer"
          >
            {isRunning ? (
              <>
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                Running Investigation...
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" />
                Run Investigation
              </>
            )}
          </button>
        </div>
      </div>

      {/* Three-part Investigation Layout */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Panel: Alert Information */}
        <div className="space-y-4 lg:col-span-3">
          <div className="rounded border border-[#383137] bg-[#201D21] p-4 transition-colors hover:border-[#55533B]">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Alert Information
            </h3>
            <dl className="mt-3 space-y-2 text-xs">
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Dataset</dt>
                <dd className="font-mono text-[#E8E1DA]">{alert.dataset}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Timestamp</dt>
                <dd className="font-mono text-[#E8E1DA]">{alert.timestamp}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Event Type</dt>
                <dd className="text-[#E8E1DA]">{alert.eventType}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Source</dt>
                <dd className="font-mono text-[#E8E1DA]">
                  {alert.sourceEntity}:{alert.sourcePort}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Destination</dt>
                <dd className="font-mono text-[#E8E1DA]">
                  {alert.destinationEntity}:{alert.destinationPort}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Protocol</dt>
                <dd className="font-mono text-[#E8E1DA]">{alert.protocol}</dd>
              </div>
            </dl>
          </div>

          <div className="rounded border border-[#383137] bg-[#201D21] p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Logistic Feature Contributions
            </h3>
            <div className="mt-3">
              <FeatureContributionChart contributions={alert.topContributions} />
            </div>
          </div>

          <div className="rounded border border-[#383137] bg-[#201D21] p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
              Initial Evidence Summary
            </h3>
            <p className="mt-2 text-xs leading-relaxed text-[#A69B96]">
              {alert.initialEvidenceSummary}
            </p>
          </div>
        </div>

        {/* Centre Panel: Investigation Timeline & Bounded Re-query */}
        <div className="space-y-4 lg:col-span-5">
          <div className="rounded border border-[#383137] bg-[#201D21] p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
                Investigation Timeline
              </h3>
              <span className="font-mono text-[11px] text-[#77716F]">
                Round {run.currentRound} / {run.maxRounds}
              </span>
            </div>

            <div className="mt-4 space-y-3">
              {run.stages.map((stage) => {
                const isExpanded = expandedStage === stage.id;
                const borderClass =
                  stage.status === 'running'
                    ? 'border-[#A85D35]'
                    : stage.status === 'completed'
                    ? stage.isReadOnly
                      ? 'border-[#896343]'
                      : 'border-[#55533B]'
                    : 'border-[#383137]';

                return (
                  <button
                    key={stage.id}
                    onClick={() =>
                      setExpandedStage(isExpanded ? null : stage.id)
                    }
                    className={`w-full rounded border ${borderClass} bg-[#171519] p-3 text-left transition-all hover:bg-[#292329]/70 cursor-pointer`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] text-[#77716F]">
                          0{stage.order}
                        </span>
                        <span className="text-xs font-semibold text-[#E8E1DA]">
                          {stage.name}
                        </span>
                        {stage.isReadOnly && (
                          <span className="inline-flex items-center gap-1 rounded border border-[#896343]/60 bg-[#896343]/15 px-1.5 py-0.5 font-mono text-[10px] text-[#E8E1DA]">
                            <Lock className="h-2.5 w-2.5" />
                            READ-ONLY
                          </span>
                        )}
                      </div>
                      <span className="font-mono text-[11px] uppercase text-[#A69B96]">
                        {stage.status}
                      </span>
                    </div>

                    <p className="mt-1.5 text-xs text-[#A69B96]">{stage.description}</p>

                    <div className="mt-2 grid grid-cols-1 gap-1.5 border-t border-[#383137]/60 pt-2 text-[11px] sm:grid-cols-2">
                      <div>
                        <span className="text-[#77716F]">Input: </span>
                        <span className="text-[#E8E1DA]">{stage.inputSummary}</span>
                      </div>
                      <div>
                        <span className="text-[#77716F]">Output: </span>
                        <span className="text-[#E8E1DA]">{stage.outputSummary}</span>
                      </div>
                    </div>

                    {isExpanded && (
                      <div className="mt-2 rounded border border-[#383137] bg-[#100F12] px-2.5 py-1.5 font-mono text-[11px] text-[#A69B96]">
                        Stage execution timestamp: {stage.timestamp}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Bounded Re-query Panel */}
          <div className="rounded border border-[#383137] bg-[#201D21] p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
                Bounded Evidence Re-query
              </h3>
              <span className="font-mono text-[11px] text-[#A85D35]">
                abs(p - {settings.classificationThreshold.toFixed(2)}) &lt;{' '}
                {settings.uncertaintyDelta.toFixed(2)}
              </span>
            </div>

            {run.requeryHistory.length === 0 ? (
              <p className="mt-3 text-xs text-[#77716F]">
                {uncertaintyActive
                  ? 'Uncertainty condition satisfied. Run Investigation to execute bounded re-query.'
                  : 'No re-query rounds triggered for this case.'}
              </p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {run.requeryHistory.map((ev) => (
                  <div
                    key={ev.round}
                    className="rounded border border-[#A85D35]/40 bg-[#171519] p-3 text-xs transition-colors hover:border-[#A85D35]"
                  >
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <span className="text-[#A85D35]">
                        ROUND {ev.round} / {run.maxRounds}
                      </span>
                      <span className="text-[#E8E1DA]">
                        +{ev.additionalEvidenceCount} records ({ev.requestedAction})
                      </span>
                    </div>
                    <p className="mt-1 text-[#A69B96]">{ev.reason}</p>
                    <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-[#77716F]">
                      <span>IDs: {ev.retrievedIds.join(', ')}</span>
                      <span>Updated Conf: {ev.updatedConfidence.toFixed(2)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Panel: Classifier Decision vs Read-Only Explanation */}
        <div className="space-y-4 lg:col-span-4">
          <div className="rounded border border-[#772B35]/60 bg-[#201D21] p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
                Classifier-Owned Verdict
              </h3>
              <ShieldAlert className="h-4 w-4 text-[#A34A48]" />
            </div>

            <div className="flex items-baseline justify-between">
              <StatusBadge status={run.finalLabel} />
              <div className="text-right">
                <div className="font-mono text-lg font-semibold text-[#E8E1DA]">
                  {conf !== null ? conf.toFixed(2) : 'Uncalibrated'}
                </div>
                <div className="text-[11px] text-[#77716F]">
                  Calibrated Confidence
                </div>
              </div>
            </div>

            <UncertaintyBandGauge
              confidence={conf}
              threshold={settings.classificationThreshold}
              delta={settings.uncertaintyDelta}
            />

            <dl className="space-y-2 border-t border-[#383137] pt-3 text-xs">
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Decision Threshold</dt>
                <dd className="font-mono text-[#E8E1DA]">
                  {settings.classificationThreshold.toFixed(2)}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Uncertainty Status</dt>
                <dd className="font-mono text-[#E8E1DA]">
                  {run.uncertaintyTriggered ? 'Triggered' : 'Within Bounds'}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Retrieval Rounds</dt>
                <dd className="font-mono text-[#E8E1DA]">
                  {run.currentRound} / {run.maxRounds}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#77716F]">Final Outcome</dt>
                <dd>
                  <StatusBadge status={run.status} />
                </dd>
              </div>
            </dl>
          </div>

          {/* Read-only Explanation */}
          <div className="rounded border border-[#896343]/60 bg-[#171519] p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A69B96]">
                Read-Only Explanation
              </h3>
              <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#896343]">
                <Lock className="h-3 w-3" />
                CANNOT ALTER VERDICT
              </span>
            </div>

            <p className="mt-3 text-xs leading-relaxed text-[#E8E1DA]">
              {run.explanationGenerated
                ? run.explanationText
                : 'Explanation is generated exclusively after the classifier verdict is saved.'}
            </p>

            <div className="mt-3 border-t border-[#383137] pt-3">
              <div className="text-[11px] uppercase tracking-wider text-[#77716F]">
                Supporting Evidence References
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {run.supportingEvidenceIds.map((id) => (
                  <button
                    key={id}
                    onClick={onOpenEvidence}
                    className="rounded border border-[#383137] bg-[#201D21] px-2 py-0.5 font-mono text-[11px] text-[#A69B96] transition-colors hover:border-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
                  >
                    {id}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
