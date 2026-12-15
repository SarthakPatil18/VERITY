import React, { useEffect, useState } from 'react';

interface LoadingScreenProps {
  onComplete: () => void;
}

const STAGES = [
  { label: 'Loading interface modules', progress: 24 },
  { label: 'Preparing investigation environment', progress: 54 },
  { label: 'Indexing evidence store and telemetry', progress: 82 },
  { label: 'Initialising workspace', progress: 100 },
];

export const LoadingScreen: React.FC<LoadingScreenProps> = ({ onComplete }) => {
  const [stageIndex, setStageIndex] = useState(0);
  const [fading, setFading] = useState(false);

  useEffect(() => {
    const timers: number[] = [];
    STAGES.forEach((_, idx) => {
      if (idx === 0) return;
      timers.push(
        window.setTimeout(() => {
          setStageIndex(idx);
        }, idx * 360)
      );
    });

    timers.push(
      window.setTimeout(() => {
        setFading(true);
      }, STAGES.length * 360 + 180)
    );

    timers.push(
      window.setTimeout(() => {
        onComplete();
      }, STAGES.length * 360 + 520)
    );

    return () => timers.forEach((t) => clearTimeout(t));
  }, [onComplete]);

  const current = STAGES[stageIndex];

  return (
    <div
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#100F12] transition-opacity duration-300 ${
        fading ? 'opacity-0 pointer-events-none' : 'opacity-100'
      }`}
    >
      <div className="w-full max-w-md px-8">
        <div className="mb-6 flex items-baseline justify-between">
          <span className="text-2xl font-semibold tracking-[0.22em] text-[#E8E1DA]">
            VERITY
          </span>
          <span className="font-mono text-xs text-[#77716F]">v0.1.0</span>
        </div>

        <p className="mb-3 font-mono text-xs tracking-[0.16em] text-[#A69B96]">
          INITIALISING INVESTIGATION ENVIRONMENT
        </p>

        <div className="h-1 w-full overflow-hidden rounded-full bg-[#201D21]">
          <div
            className="h-full rounded-full transition-all duration-300 ease-out"
            style={{
              width: `${current.progress}%`,
              background: 'linear-gradient(90deg, #4B1825 0%, #A85D35 100%)',
            }}
          />
        </div>

        <div className="mt-3 flex items-center justify-between text-xs text-[#77716F]">
          <span>{current.label}...</span>
          <span className="font-mono">{current.progress}%</span>
        </div>
      </div>
    </div>
  );
};
