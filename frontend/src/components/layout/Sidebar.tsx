import React from 'react';
import {
  LayoutDashboard,
  PlusCircle,
  Network,
  UploadCloud,
  Server,
  Settings as SettingsIcon,
  Layers,
  ShieldCheck,
  Workflow,
} from 'lucide-react';

export type NavTab = 'dashboard' | 'new-project' | 'import-center' | 'topology' | 'inventory' | 'pnetlab-automation' | 'settings';

interface SidebarProps {
  currentTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  activeProjectName?: string | null;
}

export const Sidebar: React.FC<SidebarProps> = ({
  currentTab,
  onSelectTab,
  activeProjectName,
}) => {
  const navItems = [
    { id: 'dashboard' as NavTab, label: 'Dashboard', icon: LayoutDashboard },
    { id: 'new-project' as NavTab, label: 'New Project', icon: PlusCircle },
    { id: 'import-center' as NavTab, label: 'Import Center', icon: UploadCloud },
    { id: 'topology' as NavTab, label: 'Topology Workspace', icon: Network },
    { id: 'inventory' as NavTab, label: 'Device Inventory', icon: Server },
    { id: 'pnetlab-automation' as NavTab, label: 'PNETLab Automation', icon: Workflow },
    { id: 'settings' as NavTab, label: 'Settings', icon: SettingsIcon },
  ];

  return (
    <aside className="w-64 bg-[#0a0a0d] border-r border-[#202027] flex flex-col h-screen select-none shrink-0">
      {/* Brand Header */}
      <div className="p-5 border-b border-[#202027] flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-emerald-500/20 to-cyan-500/20 border border-emerald-500/30 flex items-center justify-center">
          <Layers className="w-5 h-5 text-emerald-400" />
        </div>
        <div>
          <div className="flex items-center gap-1.5">
            <span className="font-mono font-bold text-sm tracking-wider text-zinc-100">NAC</span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono">
              v0.1
            </span>
          </div>
          <p className="text-[11px] text-zinc-400 font-medium leading-none mt-1">Network Auto-Configurator</p>
        </div>
      </div>

      {/* Active Project Banner */}
      {activeProjectName && (
        <div className="px-4 py-2.5 mx-3 mt-3 bg-[#121217] border border-[#23232c] rounded-lg">
          <p className="text-[10px] text-zinc-500 font-mono uppercase tracking-wider">Active Project</p>
          <p className="text-xs text-zinc-200 font-medium truncate mt-0.5 font-mono">{activeProjectName}</p>
        </div>
      )}

      {/* Navigation Items */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        <div className="px-3 pb-2 text-[10px] font-mono text-zinc-500 uppercase tracking-wider">
          Navigation
        </div>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = currentTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-medium transition-all ${
                isActive
                  ? 'bg-[#181820] text-emerald-400 border border-emerald-500/20 shadow-sm'
                  : 'text-zinc-400 hover:text-zinc-200 hover:bg-[#121216]'
              }`}
            >
              <Icon className={`w-4 h-4 ${isActive ? 'text-emerald-400' : 'text-zinc-400'}`} />
              <span>{item.label}</span>
              {isActive && (
                <span className="ml-auto w-1.5 h-1.5 rounded-full bg-emerald-400" />
              )}
            </button>
          );
        })}
      </nav>

      {/* Phase Status & Safety Guard */}
      <div className="p-4 border-t border-[#202027] bg-[#0c0c10]/60 space-y-3">
        <div className="flex items-center gap-2 text-zinc-400">
          <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
          <div className="text-[11px]">
            <p className="font-mono text-zinc-300 font-semibold">Phase 1: Intelligence</p>
            <p className="text-[10px] text-zinc-500">Zero-deployment safe mode</p>
          </div>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-[#1a1a22] text-[10px] font-mono text-zinc-400">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            Local Engine
          </span>
          <span className="text-zinc-400">SQLite + UNTM</span>
        </div>
      </div>
    </aside>
  );
};
