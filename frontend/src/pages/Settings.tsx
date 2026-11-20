import React from 'react';
import {
  Settings as SettingsIcon,
  Database,
  Cpu,
  Lock,
} from 'lucide-react';
import type { HealthStatus } from '../types/project';

interface SettingsProps {
  health: HealthStatus | null;
  onRefreshHealth: () => void;
}

export const Settings: React.FC<SettingsProps> = ({ health, onRefreshHealth }) => {
  return (
    <div className="p-8 max-w-4xl mx-auto space-y-8">
      {/* Page Title */}
      <div className="pb-4 border-b border-[#202028]">
        <div className="flex items-center gap-2 text-emerald-400 font-mono text-xs uppercase tracking-wider">
          <SettingsIcon className="w-4 h-4" />
          <span>System Environment</span>
        </div>
        <h2 className="text-xl font-bold text-zinc-100 mt-1">Application Settings & Diagnostics</h2>
        <p className="text-xs text-zinc-400 mt-0.5">
          Local configuration status, database integrity, and Phase 1 safety compliance.
        </p>
      </div>

      {/* Phase 1 Safety Enforcement Card */}
      <div className="bg-[#101015] border border-emerald-500/30 rounded-xl p-5 relative overflow-hidden">
        <div className="flex items-start gap-3">
          <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 shrink-0">
            <Lock className="w-5 h-5" />
          </div>
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-zinc-100 font-mono">
                Phase 1 Safety Policy Enforced
              </h3>
              <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono">
                ACTIVE
              </span>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              In accordance with project architecture safety mandates, network device push and automated configuration deployment are strictly disabled in Phase 1. All processing, topology analysis, and UNTM schema generations run locally with zero cloud dependencies and no external credential exposure.
            </p>
          </div>
        </div>
      </div>

      {/* Backend & Database Diagnostics */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-[#1b1b24]">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-emerald-400" />
            <h3 className="text-xs font-mono font-semibold text-zinc-300 uppercase tracking-wider">
              Backend Engine & Database
            </h3>
          </div>
          <button
            onClick={onRefreshHealth}
            className="text-xs font-mono text-emerald-400 hover:text-emerald-300 underline"
          >
            Run Diagnostic Ping
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">FastAPI Service</span>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-zinc-200 font-semibold">{health?.service || 'nac-backend'}</span>
              <span className="text-emerald-400">v{health?.version || '0.1.0'}</span>
            </div>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Database Engine</span>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-zinc-200 font-semibold">SQLite 3 (Local-First)</span>
              <span className="text-emerald-400">{health?.database || 'connected'}</span>
            </div>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">API Prefix</span>
            <span className="text-zinc-200 font-semibold mt-1 block">/api</span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Execution Host</span>
            <span className="text-zinc-200 font-semibold mt-1 block">Windows (win32 / PowerShell)</span>
          </div>
        </div>
      </div>

      {/* Platform Adapter Readiness */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
        <div className="flex items-center gap-2 pb-3 border-b border-[#1b1b24]">
          <Cpu className="w-4 h-4 text-cyan-400" />
          <h3 className="text-xs font-mono font-semibold text-zinc-300 uppercase tracking-wider">
            Target Platform Adapters
          </h3>
        </div>

        <div className="space-y-2.5 text-xs font-mono">
          <div className="flex items-center justify-between p-3 rounded-lg bg-[#0c0c10] border border-[#1b1b24]">
            <div>
              <p className="font-semibold text-zinc-200">Universal Network Topology Model (UNTM)</p>
              <p className="text-[11px] text-zinc-500">Agnostic JSON schema for all network devices, ports, and links</p>
            </div>
            <span className="px-2 py-1 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[10px]">
              Ready (v1.0.0)
            </span>
          </div>

          <div className="flex items-center justify-between p-3 rounded-lg bg-[#0c0c10] border border-[#1b1b24]">
            <div>
              <p className="font-semibold text-zinc-200">PNETLab Parser (.unl)</p>
              <p className="text-[11px] text-zinc-500">XML Lab parser to UNTM converter pipeline</p>
            </div>
            <span className="px-2 py-1 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 text-[10px]">
              Foundation Loaded
            </span>
          </div>

          <div className="flex items-center justify-between p-3 rounded-lg bg-[#0c0c10] border border-[#1b1b24]">
            <div>
              <p className="font-semibold text-zinc-200">Cisco Packet Tracer Integrator</p>
              <p className="text-[11px] text-zinc-500">Cisco simulated device mappings and configuration export</p>
            </div>
            <span className="px-2 py-1 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 text-[10px]">
              Foundation Loaded
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
