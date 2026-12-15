import React from 'react';
import {
  Activity,
  BarChart3,
  Database,
  FileText,
  GitBranch,
  Globe2,
  LayoutDashboard,
  ListFilter,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
} from 'lucide-react';
import type { NavPage } from '../types/verity';

interface SidebarProps {
  activePage: NavPage;
  collapsed: boolean;
  onToggleCollapse: () => void;
  onNavigate: (page: NavPage) => void;
  onReturnToGlobe: () => void;
}

const NAV_ITEMS: { id: NavPage; label: string; icon: React.FC<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'queue', label: 'Alert Queue', icon: ListFilter },
  { id: 'investigation', label: 'Investigation', icon: Activity },
  { id: 'evidence', label: 'Evidence Explorer', icon: Database },
  { id: 'workflow', label: 'Agent Workflow', icon: GitBranch },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'reports', label: 'Reports', icon: FileText },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activePage,
  collapsed,
  onToggleCollapse,
  onNavigate,
  onReturnToGlobe,
}) => {
  return (
    <aside
      className={`flex shrink-0 flex-col border-r border-[#383137] bg-[#131216] transition-all duration-200 ${
        collapsed ? 'w-16' : 'w-56'
      }`}
    >
      <div className="flex h-14 items-center justify-between border-b border-[#383137] px-3">
        {!collapsed && (
          <button
            onClick={onReturnToGlobe}
            className="pl-2 text-left transition-opacity hover:opacity-80 cursor-pointer"
            title="Return to 3D Earth Overview"
          >
            <div className="text-sm font-semibold tracking-[0.2em] text-[#E8E1DA]">
              VERITY
            </div>
            <div className="text-[10px] text-[#77716F]">Investigation Triage</div>
          </button>
        )}

        <button
          onClick={onToggleCollapse}
          className={`flex h-8 w-8 items-center justify-center rounded border border-transparent text-[#A69B96] transition-colors hover:border-[#383137] hover:bg-[#201D21] hover:text-[#E8E1DA] cursor-pointer ${
            collapsed ? 'mx-auto' : ''
          }`}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4" />
          ) : (
            <PanelLeftClose className="h-4 w-4" />
          )}
        </button>
      </div>

      <nav className="flex-1 space-y-1 px-2 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              title={collapsed ? item.label : undefined}
              className={`group flex w-full items-center gap-3 rounded px-3 py-2 text-left text-xs font-medium transition-all cursor-pointer ${
                active
                  ? 'border-l-2 border-[#A34A48] bg-[#4B1825]/45 text-[#E8E1DA]'
                  : 'border-l-2 border-transparent text-[#A69B96] hover:bg-[#201D21] hover:text-[#E8E1DA]'
              } ${collapsed ? 'justify-center px-0' : ''}`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 transition-transform group-hover:scale-105 ${
                  active ? 'text-[#E8E1DA]' : 'text-[#77716F] group-hover:text-[#E8E1DA]'
                }`}
              />
              {!collapsed && <span>{item.label}</span>}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-[#383137] p-2">
        <button
          onClick={onReturnToGlobe}
          title="Return to Global View"
          className={`flex w-full items-center gap-2.5 rounded px-2.5 py-2 text-xs text-[#A69B96] transition-colors hover:bg-[#201D21] hover:text-[#E8E1DA] cursor-pointer ${
            collapsed ? 'justify-center px-0' : ''
          }`}
        >
          <Globe2 className="h-4 w-4 shrink-0 text-[#A85D35]" />
          {!collapsed && <span>Global View</span>}
        </button>
      </div>
    </aside>
  );
};
