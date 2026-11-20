import React from 'react';
import { Plus, RefreshCw, Terminal, CheckCircle2, AlertTriangle, XCircle } from 'lucide-react';
import type { HealthStatus } from '../../types/project';

interface HeaderProps {
  title: string;
  subtitle?: string;
  health: HealthStatus | null;
  healthLoading: boolean;
  onRefreshHealth: () => void;
  onQuickNewProject: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  title,
  subtitle,
  health,
  healthLoading,
  onRefreshHealth,
  onQuickNewProject,
}) => {
  const getHealthBadge = () => {
    if (healthLoading) {
      return (
        <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#16161d] border border-[#262632] text-xs font-mono text-zinc-400">
          <RefreshCw className="w-3.5 h-3.5 animate-spin text-zinc-400" />
          Checking...
        </span>
      );
    }
    if (!health || health.status === 'offline') {
      return (
        <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-rose-950/40 border border-rose-800/40 text-xs font-mono text-rose-400">
          <XCircle className="w-3.5 h-3.5 text-rose-400" />
          Backend Offline
        </span>
      );
    }
    if (health.status === 'healthy') {
      return (
        <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-950/40 border border-emerald-800/40 text-xs font-mono text-emerald-400">
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          API Healthy
        </span>
      );
    }
    return (
      <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-amber-950/40 border border-amber-800/40 text-xs font-mono text-amber-400">
        <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
        API Degraded
      </span>
    );
  };

  return (
    <header className="h-16 bg-[#0a0a0d] border-b border-[#202027] px-6 flex items-center justify-between shrink-0">
      <div>
        <h1 className="text-base font-semibold text-zinc-100 flex items-center gap-2">
          {title}
        </h1>
        {subtitle && <p className="text-xs text-zinc-400">{subtitle}</p>}
      </div>

      <div className="flex items-center gap-3">
        {/* Environment Tag */}
        <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#121217] border border-[#23232c] text-xs font-mono text-zinc-400">
          <Terminal className="w-3.5 h-3.5 text-cyan-400" />
          <span>Local Engine (Win32)</span>
        </div>

        {/* Backend Health Badge */}
        <button
          onClick={onRefreshHealth}
          title="Click to re-check backend connection"
          className="hover:opacity-80 transition-opacity"
        >
          {getHealthBadge()}
        </button>

        {/* Quick New Project Button */}
        <button
          onClick={onQuickNewProject}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500 text-zinc-950 font-medium text-xs hover:bg-emerald-400 transition-colors shadow-sm font-mono"
        >
          <Plus className="w-4 h-4 stroke-[2.5]" />
          <span>New Project</span>
        </button>
      </div>
    </header>
  );
};
