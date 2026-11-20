import React, { useState, useEffect } from 'react';
import {
  Settings as SettingsIcon,
  Database,
  Cpu,
  Lock,
  Play,
  Square,
  RefreshCw,
  Layers,
  ChevronDown,
  ChevronUp,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import type { HealthStatus } from '../types/project';
import type { PacketTracerStatusResponse, PacketTracerCatalogResponse } from '../types/packet_tracer';
import {
  getPacketTracerStatus,
  launchPacketTracer,
  terminatePacketTracer,
  getPacketTracerCatalog,
} from '../api/packet_tracer';

interface SettingsProps {
  health: HealthStatus | null;
  onRefreshHealth: () => void;
}

export const Settings: React.FC<SettingsProps> = ({ health, onRefreshHealth }) => {
  const [ptStatus, setPtStatus] = useState<PacketTracerStatusResponse | null>(null);
  const [ptCatalog, setPtCatalog] = useState<PacketTracerCatalogResponse | null>(null);
  const [loadingPt, setLoadingPt] = useState<boolean>(false);
  const [actionMessage, setActionMessage] = useState<{ text: string; type: 'success' | 'error' | 'info' } | null>(null);
  const [showCatalog, setShowCatalog] = useState<boolean>(false);

  const fetchPtStatus = async () => {
    setLoadingPt(true);
    try {
      const data = await getPacketTracerStatus();
      setPtStatus(data);
    } catch (err: unknown) {
      console.error('Failed to query Packet Tracer status:', err);
    } finally {
      setLoadingPt(false);
    }
  };

  const fetchCatalog = async () => {
    try {
      const data = await getPacketTracerCatalog();
      setPtCatalog(data);
    } catch (err: unknown) {
      console.error('Failed to query Packet Tracer catalog:', err);
    }
  };

  useEffect(() => {
    fetchPtStatus();
    fetchCatalog();
  }, []);

  const handleLaunch = async () => {
    setLoadingPt(true);
    setActionMessage(null);
    try {
      const res = await launchPacketTracer({ timeout_seconds: 10 });
      if (res.success) {
        setActionMessage({ text: res.message, type: 'success' });
      } else {
        setActionMessage({ text: res.message, type: 'error' });
      }
      await fetchPtStatus();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Launch failed';
      setActionMessage({ text: `Launch error: ${msg}`, type: 'error' });
    } finally {
      setLoadingPt(false);
    }
  };

  const handleTerminate = async () => {
    setLoadingPt(true);
    setActionMessage(null);
    try {
      const res = await terminatePacketTracer({ force: true });
      if (res.success) {
        setActionMessage({ text: res.message, type: 'info' });
      } else {
        setActionMessage({ text: res.message, type: 'error' });
      }
      await fetchPtStatus();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Terminate failed';
      setActionMessage({ text: `Terminate error: ${msg}`, type: 'error' });
    } finally {
      setLoadingPt(false);
    }
  };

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
          Local configuration status, database integrity, and Cisco Packet Tracer 9.0.0 integration bridge.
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

      {/* Cisco Packet Tracer 9.0.0 Integration Bridge (Task 06) */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-[#1b1b24]">
          <div className="flex items-center gap-2">
            <Cpu className="w-4 h-4 text-cyan-400" />
            <h3 className="text-xs font-mono font-semibold text-zinc-300 uppercase tracking-wider">
              Cisco Packet Tracer 9.0.0 Bridge (Local)
            </h3>
          </div>
          <button
            onClick={fetchPtStatus}
            disabled={loadingPt}
            className="flex items-center gap-1.5 text-xs font-mono text-cyan-400 hover:text-cyan-300 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingPt ? 'animate-spin' : ''}`} />
            <span>Refresh Bridge</span>
          </button>
        </div>

        {/* Action message banner */}
        {actionMessage && (
          <div
            className={`p-3 rounded-lg text-xs font-mono flex items-center gap-2 ${
              actionMessage.type === 'success'
                ? 'bg-emerald-500/10 border border-emerald-500/20 text-emerald-400'
                : actionMessage.type === 'error'
                ? 'bg-red-500/10 border border-red-500/20 text-red-400'
                : 'bg-cyan-500/10 border border-cyan-500/20 text-cyan-400'
            }`}
          >
            {actionMessage.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 shrink-0" />
            )}
            <span>{actionMessage.text}</span>
          </div>
        )}

        {/* Installation & Runtime Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs font-mono">
          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Installation Status</span>
            <div className="flex items-center gap-2 mt-1">
              <span
                className={`w-2 h-2 rounded-full ${
                  ptStatus?.installation.is_valid ? 'bg-emerald-400' : 'bg-red-400'
                }`}
              />
              <span className="text-zinc-200 font-semibold">
                {ptStatus?.installation.is_valid
                  ? `Installed (v${ptStatus.installation.version})`
                  : 'Not Detected'}
              </span>
            </div>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              {ptStatus?.installation.architecture || 'Windows PE'}
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Process Lifecycle</span>
            <div className="flex items-center gap-2 mt-1">
              <span
                className={`w-2 h-2 rounded-full ${
                  ptStatus?.process.is_running ? 'bg-cyan-400 animate-pulse' : 'bg-zinc-600'
                }`}
              />
              <span className="text-zinc-200 font-semibold">
                {ptStatus?.process.is_running
                  ? `Running (PIDs: ${ptStatus.process.running_pids.join(', ')})`
                  : 'Idle / Not Running'}
              </span>
            </div>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              {ptStatus?.process.launched_by_nac ? 'Spawned by NAC Bridge' : 'Standby Mode'}
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">IPC TCP Socket</span>
            <div className="flex items-center gap-2 mt-1">
              <span
                className={`w-2 h-2 rounded-full ${
                  ptStatus?.process.ipc_listening ? 'bg-emerald-400' : 'bg-zinc-600'
                }`}
              />
              <span className="text-zinc-200 font-semibold">
                Port {ptStatus?.process.ipc_port || 39000}
              </span>
            </div>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              {ptStatus?.process.ipc_listening ? 'Listening / Ready' : 'Socket Closed'}
            </span>
          </div>
        </div>

        {/* Path Info */}
        <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg text-xs font-mono">
          <span className="text-zinc-500 block text-[10px] uppercase">Resolved Executable Path</span>
          <span className="text-zinc-300 break-all select-all mt-0.5 block">
            {ptStatus?.installation.path || ptStatus?.default_configured_path || 'D:\\cisco packet\\Cisco Packet Tracer 9.0.0\\bin\\PacketTracer.exe'}
          </span>
        </div>

        {/* Action Buttons */}
        <div className="flex flex-wrap items-center gap-3 pt-2">
          <button
            onClick={handleLaunch}
            disabled={loadingPt || !ptStatus?.installation.is_valid}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-400 hover:bg-cyan-500/20 disabled:opacity-40 text-xs font-mono font-medium transition-colors"
          >
            <Play className="w-3.5 h-3.5" />
            <span>Launch Packet Tracer</span>
          </button>

          <button
            onClick={handleTerminate}
            disabled={loadingPt || !ptStatus?.process.is_running}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 hover:bg-red-500/20 disabled:opacity-40 text-xs font-mono font-medium transition-colors"
          >
            <Square className="w-3.5 h-3.5" />
            <span>Terminate Process</span>
          </button>

          <button
            onClick={() => setShowCatalog(!showCatalog)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#14141c] border border-[#242432] text-zinc-300 hover:text-zinc-100 text-xs font-mono transition-colors ml-auto"
          >
            <Layers className="w-3.5 h-3.5 text-cyan-400" />
            <span>{showCatalog ? 'Hide Hardware Catalog' : 'View Hardware Catalog'}</span>
            {showCatalog ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>

        {/* Collapsible Hardware Catalog */}
        {showCatalog && ptCatalog && (
          <div className="mt-4 pt-4 border-t border-[#1b1b24] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono text-zinc-400 font-semibold uppercase">
                Verified Cisco Packet Tracer Hardware ({ptCatalog.total_models} models)
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs font-mono">
              {ptCatalog.supported_devices.map((dev) => (
                <div
                  key={dev.model_name}
                  className="p-2.5 rounded bg-[#09090d] border border-[#1b1b24] space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-zinc-200">{dev.model_name}</span>
                    <span className="px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-400 text-[10px]">
                      {dev.untm_role}
                    </span>
                  </div>
                  <p className="text-[11px] text-zinc-400 line-clamp-1">{dev.description}</p>
                  <p className="text-[10px] text-zinc-500 truncate">
                    Ports: {dev.default_interfaces.slice(0, 3).join(', ')}
                    {dev.default_interfaces.length > 3 ? ` +${dev.default_interfaces.length - 3} more` : ''}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}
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

      {/* Target Platform Adapters Status */}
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
              Ready (v1.1.0)
            </span>
          </div>

          <div className="flex items-center justify-between p-3 rounded-lg bg-[#0c0c10] border border-[#1b1b24]">
            <div>
              <p className="font-semibold text-zinc-200">PNETLab Parser (.unl)</p>
              <p className="text-[11px] text-zinc-500">XML Lab parser to UNTM converter pipeline</p>
            </div>
            <span className="px-2 py-1 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[10px]">
              Ready (v1.0.0)
            </span>
          </div>

          <div className="flex items-center justify-between p-3 rounded-lg bg-[#0c0c10] border border-[#1b1b24]">
            <div>
              <p className="font-semibold text-zinc-200">Cisco Packet Tracer Integrator</p>
              <p className="text-[11px] text-zinc-500">Local Bridge & Hardware Catalog mapping for Packet Tracer 9.0.0</p>
            </div>
            <span className="px-2 py-1 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[10px]">
              Bridge Connected (v9.0.0)
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
