import React from 'react';
import { Menu, RotateCcw, Search, User } from 'lucide-react';
import { ThemeToggle } from './ThemeToggle';
import type { DatasetEnv, NavPage } from '../types/verity';

interface TopBarProps {
  activePage: NavPage;
  datasetEnv: DatasetEnv;
  backendConnected: boolean;
  searchQuery: string;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  onSearchChange: (value: string) => void;
  onResetSession: () => void;
  onToggleSidebar: () => void;
}

const PAGE_TITLES: Record<NavPage, string> = {
  overview: 'Investigation Overview',
  queue: 'Alert Queue',
  investigation: 'Investigation Workspace',
  evidence: 'Evidence Explorer',
  workflow: 'Agent Workflow',
  analytics: 'Analytics and Evaluation',
  reports: 'Investigation Reports',
  settings: 'System Settings',
};

export const TopBar: React.FC<TopBarProps> = ({
  activePage,
  datasetEnv,
  backendConnected,
  searchQuery,
  theme,
  onToggleTheme,
  onSearchChange,
  onResetSession,
  onToggleSidebar,
}) => {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#383137] bg-[#171519]/90 backdrop-blur-md px-4 lg:px-6">
      <div className="flex items-center gap-3">
        <button
          onClick={onToggleSidebar}
          className="flex h-8 w-8 items-center justify-center rounded border border-[#383137] bg-[#201D21] text-[#A69B96] transition-colors hover:border-[#A85D35] hover:text-[#E8E1DA] lg:hidden cursor-pointer"
          title="Toggle navigation"
        >
          <Menu className="h-4 w-4" />
        </button>

        <h2 className="text-sm font-semibold tracking-wide text-[#E8E1DA]">
          {PAGE_TITLES[activePage]}
        </h2>
        <span className="hidden rounded border border-[#383137] bg-[#201D21] px-2 py-0.5 font-mono text-[11px] text-[#A69B96] sm:inline-block">
          {datasetEnv}
        </span>
        <span className="hidden items-center gap-1.5 rounded border border-[#55533B]/60 bg-[#55533B]/15 px-2 py-0.5 font-mono text-[11px] text-[#E8E1DA] md:inline-flex">
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              backendConnected ? 'bg-[#777451]' : 'bg-[#A85D35]'
            }`}
          />
          {backendConnected ? 'API ONLINE' : 'LOCAL TELEMETRY'}
        </span>
      </div>

      <div className="flex items-center gap-2.5">
        <div className="relative hidden md:block">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#77716F]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search Alert ID or IP..."
            className="w-52 rounded border border-[#383137] bg-[#100F12] py-1.5 pl-8 pr-3 text-xs text-[#E8E1DA] placeholder-[#77716F] transition-colors focus:border-[#A85D35] focus:outline-none"
          />
        </div>

        <ThemeToggle theme={theme} onToggle={onToggleTheme} />

        <button
          onClick={onResetSession}
          className="flex items-center gap-1.5 rounded border border-[#383137] bg-[#201D21] px-2.5 py-1.5 text-xs text-[#A69B96] transition-colors hover:border-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
          title="Reset investigation session state"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Reset Session</span>
        </button>

        <div className="flex items-center gap-2 rounded border border-[#383137] bg-[#201D21] px-2.5 py-1 text-xs text-[#A69B96]">
          <User className="h-3.5 w-3.5 text-[#77716F]" />
          <span className="hidden lg:inline">SOC Analyst</span>
        </div>
      </div>
    </header>
  );
};
