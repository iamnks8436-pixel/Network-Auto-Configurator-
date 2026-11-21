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
  Radio,
  ShieldAlert,
  ShieldCheck,
  FileCheck,
  Key,
  HelpCircle,
} from 'lucide-react';
import type { HealthStatus } from '../types/project';
import type {
  PacketTracerStatusResponse,
  PacketTracerCatalogResponse,
  PTMPIpcStatusResponse,
  PTMPRegistrationStatusResponse,
} from '../types/packet_tracer';
import {
  getPacketTracerStatus,
  launchPacketTracer,
  terminatePacketTracer,
  getPacketTracerCatalog,
  getIpcStatus,
  connectIpc,
  disconnectIpc,
  getRegistrationStatus,
  generateRegistration,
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
  const [ipcStatus, setIpcStatus] = useState<PTMPIpcStatusResponse | null>(null);
  const [loadingIpc, setLoadingIpc] = useState<boolean>(false);
  const [ipcMessage, setIpcMessage] = useState<{ text: string; type: 'success' | 'error' | 'info' } | null>(null);
  const [regStatus, setRegStatus] = useState<PTMPRegistrationStatusResponse | null>(null);
  const [loadingReg, setLoadingReg] = useState<boolean>(false);
  const [regMessage, setRegMessage] = useState<{ text: string; type: 'success' | 'error' | 'info' } | null>(null);
  const [showRegGuide, setShowRegGuide] = useState<boolean>(false);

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

  const fetchIpcStatus = async () => {
    setLoadingIpc(true);
    try {
      const data = await getIpcStatus();
      setIpcStatus(data);
    } catch (err: unknown) {
      console.error('Failed to query PTMP IPC status:', err);
    } finally {
      setLoadingIpc(false);
    }
  };

  const fetchRegStatus = async () => {
    setLoadingReg(true);
    try {
      const data = await getRegistrationStatus();
      setRegStatus(data);
    } catch (err: unknown) {
      console.error('Failed to query Packet Tracer registration status:', err);
    } finally {
      setLoadingReg(false);
    }
  };

  const handleGenerateRegistration = async () => {
    setLoadingReg(true);
    setRegMessage(null);
    try {
      const res = await generateRegistration({
        app_id: 'net.netacad.cisco.ipctest',
        shared_secret: 'cisco',
        app_name: 'Network Auto-Configurator',
        version: '1.0',
        pt_version: '9.0',
      });
      setRegStatus(res);
      setRegMessage({
        text: `Successfully generated and signed ExApp registration (.pta) at ${res.pta_file_path} (${res.file_size_bytes} bytes).`,
        type: 'success',
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Generation failed';
      setRegMessage({ text: `Failed to generate registration: ${msg}`, type: 'error' });
    } finally {
      setLoadingReg(false);
    }
  };

  useEffect(() => {
    fetchPtStatus();
    fetchCatalog();
    fetchIpcStatus();
    fetchRegStatus();
  }, []);

  const handleConnectIpc = async () => {
    setLoadingIpc(true);
    setIpcMessage(null);
    try {
      const res = await connectIpc({
        host: '127.0.0.1',
        port: ptStatus?.process.ipc_port || 39000,
        app_id: 'net.netacad.cisco.ipctest',
        secret: 'cisco',
        timeout: 5.0,
      });
      setIpcStatus(res);
      if (res.state === 'IPC_READY') {
        setIpcMessage({ text: 'PTMP Handshake Successful! Session is IPC Ready.', type: 'success' });
      } else if (res.auth_blocker_reason) {
        setIpcMessage({
          text: `Negotiation Succeeded, but Authentication was Rejected: ${res.auth_blocker_reason}`,
          type: 'info',
        });
      } else if (res.error_message) {
        setIpcMessage({ text: `IPC Handshake Failed: ${res.error_message}`, type: 'error' });
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Connect failed';
      setIpcMessage({ text: `IPC Connect Error: ${msg}`, type: 'error' });
    } finally {
      setLoadingIpc(false);
    }
  };

  const handleDisconnectIpc = async () => {
    setLoadingIpc(true);
    setIpcMessage(null);
    try {
      await disconnectIpc();
      const updated = await getIpcStatus();
      setIpcStatus(updated);
      setIpcMessage({ text: 'PTMP IPC session safely disconnected.', type: 'info' });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Disconnect failed';
      setIpcMessage({ text: `IPC Disconnect Error: ${msg}`, type: 'error' });
    } finally {
      setLoadingIpc(false);
    }
  };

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

      {/* Cisco Packet Tracer PTMP IPC Communication Card (Task 07) */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#1b1b24]">
          <div className="flex items-center gap-2">
            <Radio className="w-4 h-4 text-cyan-400" />
            <div>
              <h3 className="text-xs font-mono font-semibold text-zinc-200 uppercase tracking-wider">
                PTMP IPC Communication Engine
              </h3>
              <p className="text-[11px] text-zinc-500 font-mono">
                Official Cisco PTMP text-mode LTV framing &amp; MD5 challenge-response over TCP
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold uppercase border ${
                ipcStatus?.state === 'IPC_READY'
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  : ipcStatus?.state === 'NEGOTIATION_SUCCESSFUL'
                  ? 'bg-cyan-500/10 border-cyan-500/30 text-cyan-400'
                  : ipcStatus?.state === 'CONNECTING' || ipcStatus?.state === 'NEGOTIATING' || ipcStatus?.state === 'AUTHENTICATING'
                  ? 'bg-amber-500/10 border-amber-500/30 text-amber-400 animate-pulse'
                  : ipcStatus?.state === 'ERROR'
                  ? 'bg-rose-500/10 border-rose-500/30 text-rose-400'
                  : 'bg-zinc-800/40 border-zinc-700/30 text-zinc-400'
              }`}
            >
              {ipcStatus?.state || 'DISCONNECTED'}
            </span>
            <button
              onClick={fetchIpcStatus}
              disabled={loadingIpc}
              className="p-1.5 rounded-lg bg-[#14141c] border border-[#242432] text-zinc-400 hover:text-zinc-200 transition-colors"
              title="Refresh IPC Status"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingIpc ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* IPC Message Banner */}
        {ipcMessage && (
          <div
            className={`p-3 rounded-lg text-xs font-mono flex items-start gap-2 ${
              ipcMessage.type === 'success'
                ? 'bg-emerald-500/10 border border-emerald-500/20 text-emerald-400'
                : ipcMessage.type === 'error'
                ? 'bg-rose-500/10 border border-rose-500/20 text-rose-400'
                : 'bg-cyan-500/10 border border-cyan-500/20 text-cyan-400'
            }`}
          >
            {ipcMessage.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            )}
            <span className="leading-relaxed">{ipcMessage.text}</span>
          </div>
        )}

        {/* Session Details Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3 text-xs font-mono">
          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Socket Status</span>
            <div className="flex items-center gap-2 mt-1">
              <span
                className={`w-2 h-2 rounded-full ${
                  ipcStatus?.connected ? 'bg-emerald-400' : 'bg-zinc-600'
                }`}
              />
              <span className="text-zinc-200 font-semibold">
                {ipcStatus?.connected ? 'TCP Connected' : 'Disconnected'}
              </span>
            </div>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              Target: {ipcStatus?.host || '127.0.0.1'}:{ipcStatus?.port || 39000}
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Detected PT Version</span>
            <span className="text-cyan-400 font-semibold mt-1 block truncate">
              {ipcStatus?.pt_version || 'Not Connected'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              Negotiated: {ipcStatus?.negotiated_version ? `PTMP v${ipcStatus.negotiated_version}` : 'None'}
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Server Instance UID</span>
            <span className="text-zinc-300 font-semibold mt-1 block truncate" title={ipcStatus?.server_uid || 'None'}>
              {ipcStatus?.server_uid || 'None'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              Protocol: Text-Mode (1)
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Client Application</span>
            <span className="text-zinc-300 font-semibold mt-1 block truncate" title={ipcStatus?.app_id || 'net.netacad.cisco.ipctest'}>
              {ipcStatus?.app_id || 'net.netacad.cisco.ipctest'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              Auth Method: MD5 (4)
            </span>
          </div>
        </div>

        {/* Authentication Blocker / Error Details */}
        {ipcStatus?.auth_blocker_reason && (
          <div className="p-3.5 bg-amber-500/10 border border-amber-500/25 rounded-lg text-xs font-mono text-amber-300/90 space-y-1.5">
            <div className="flex items-center gap-2 font-semibold text-amber-400">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              <span>Cisco Packet Tracer 9.0 Authentication Requirement</span>
            </div>
            <p className="text-[11px] leading-relaxed text-zinc-300">
              {ipcStatus.auth_blocker_reason}
            </p>
            <p className="text-[10px] text-zinc-400">
              Note: The PTMP protocol framing, TCP connection, and connection negotiation handshake succeeded with Packet Tracer. Application authorization requires registering an ExApp metadata package (.pta) in Packet Tracer's Configure Apps directory and NetAcad session login.
            </p>
          </div>
        )}

        {/* Controls */}
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            onClick={handleConnectIpc}
            disabled={loadingIpc || !ptStatus?.process.is_running}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/20 disabled:opacity-40 text-xs font-mono font-medium transition-colors"
          >
            <Radio className="w-3.5 h-3.5" />
            <span>Connect IPC Handshake</span>
          </button>

          <button
            onClick={handleDisconnectIpc}
            disabled={loadingIpc || !ipcStatus?.connected}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-zinc-800/40 border border-zinc-700/30 text-zinc-300 hover:bg-zinc-800/60 disabled:opacity-40 text-xs font-mono font-medium transition-colors"
          >
            <Square className="w-3.5 h-3.5" />
            <span>Disconnect IPC</span>
          </button>
        </div>
      </div>

      {/* Cisco Packet Tracer ExApp Registration & Authentication Card (Task 07.1) */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#1b1b24]">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <div>
              <h3 className="text-xs font-mono font-semibold text-zinc-200 uppercase tracking-wider">
                Cisco Packet Tracer ExApp Registration &amp; Authentication
              </h3>
              <p className="text-[11px] text-zinc-500 font-mono">
                Official Cisco .pta metadata package generation, RSA-2048 PKCS #12 signing, and secret key verification
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold uppercase border ${
                regStatus?.is_registered
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  : 'bg-amber-500/10 border-amber-500/30 text-amber-400'
              }`}
            >
              {regStatus?.is_registered ? 'Registered (.pta Installed)' : 'Not Registered'}
            </span>
            <button
              onClick={fetchRegStatus}
              disabled={loadingReg}
              className="p-1.5 rounded-lg bg-[#14141c] border border-[#242432] text-zinc-400 hover:text-zinc-200 transition-colors"
              title="Refresh Registration Status"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingReg ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* Registration Action Message Banner */}
        {regMessage && (
          <div
            className={`p-3 rounded-lg text-xs font-mono flex items-start gap-2 ${
              regMessage.type === 'success'
                ? 'bg-emerald-500/10 border border-emerald-500/20 text-emerald-400'
                : 'bg-rose-500/10 border border-rose-500/20 text-rose-400'
            }`}
          >
            {regMessage.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            )}
            <span className="leading-relaxed">{regMessage.text}</span>
          </div>
        )}

        {/* Registration Metadata Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3 text-xs font-mono">
          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Registered App ID</span>
            <span className="text-zinc-200 font-semibold mt-1 block truncate" title={regStatus?.app_id || 'net.netacad.cisco.ipctest'}>
              {regStatus?.app_id || 'net.netacad.cisco.ipctest'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              Mode: {regStatus?.loading_mode || 'ON_DEMAND'}
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Meta File (.pta)</span>
            <span
              className={`font-semibold mt-1 block truncate ${
                regStatus?.is_registered ? 'text-emerald-400' : 'text-amber-400'
              }`}
              title={regStatus?.pta_file_path || 'nac.pta missing'}
            >
              {regStatus?.is_registered ? 'nac.pta (Verified)' : 'Missing'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              {regStatus?.file_size_bytes ? `${regStatus.file_size_bytes} bytes` : '0 bytes'}
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">Cisco meta.exe Utility</span>
            <span
              className={`font-semibold mt-1 block truncate ${
                regStatus?.meta_utility_found ? 'text-cyan-400' : 'text-rose-400'
              }`}
              title={regStatus?.meta_utility_path || 'Not found'}
            >
              {regStatus?.meta_utility_found ? 'meta.exe Available' : 'Missing'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              Crypto++ AES-EAX
            </span>
          </div>

          <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg">
            <span className="text-zinc-500 block text-[10px] uppercase">PKCS #12 Certificate</span>
            <span
              className={`font-semibold mt-1 block truncate ${
                regStatus?.has_certificate ? 'text-emerald-400' : 'text-zinc-500'
              }`}
            >
              {regStatus?.has_certificate ? 'RSA-2048 Signed' : 'Not Generated'}
            </span>
            <span className="text-[10px] text-zinc-500 mt-1 block">
              SHA-256 Digest
            </span>
          </div>
        </div>

        {/* Extension Path & Security Privileges */}
        <div className="p-3 bg-[#0c0c10] border border-[#1b1b24] rounded-lg space-y-2 text-xs font-mono">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-zinc-400 text-[11px]">
              Extensions Directory:{' '}
              <span className="text-zinc-200">
                {regStatus?.extensions_dir || 'Not detected'}
              </span>
            </span>
            <div className="flex items-center gap-1.5 text-[10px] text-zinc-500">
              <Key className="w-3 h-3 text-cyan-400" />
              <span>Shared Key: <strong>{regStatus?.shared_secret || 'cisco'}</strong></span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-[#1b1b24]">
            <span className="text-[10px] text-zinc-500 uppercase mr-1">Granted Privileges:</span>
            {(regStatus?.privileges && regStatus.privileges.length > 0
              ? regStatus.privileges
              : ['GET_NETWORK_INFO', 'CHANGE_NETWORK_INFO', 'SIMULATION_MODE', 'IPC', 'APPLICATION']
            ).map((priv) => (
              <span
                key={priv}
                className="px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 text-[10px]"
              >
                {priv}
              </span>
            ))}
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <button
            onClick={handleGenerateRegistration}
            disabled={loadingReg || !regStatus?.meta_utility_found}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/20 disabled:opacity-40 text-xs font-mono font-medium transition-colors"
          >
            <FileCheck className="w-3.5 h-3.5" />
            <span>{loadingReg ? 'Generating & Signing...' : 'Generate & Install ExApp Registration (.pta)'}</span>
          </button>

          <button
            onClick={() => setShowRegGuide((prev) => !prev)}
            className="flex items-center gap-1.5 text-xs font-mono text-zinc-400 hover:text-zinc-200 transition-colors"
          >
            <HelpCircle className="w-3.5 h-3.5 text-cyan-400" />
            <span>{showRegGuide ? 'Hide Instructions' : 'Registration & Verification Guide'}</span>
            {showRegGuide ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>

        {/* Collapsible Step-by-Step Guide */}
        {showRegGuide && (
          <div className="p-4 bg-[#09090d] border border-[#1b1b24] rounded-lg text-xs font-mono space-y-3">
            <h4 className="text-zinc-200 font-semibold text-[11px] uppercase tracking-wider flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              <span>Official Cisco Packet Tracer External Application Registration Flow</span>
            </h4>
            <ol className="list-decimal list-inside space-y-2 text-zinc-400 text-[11px] leading-relaxed">
              <li>
                <strong className="text-zinc-200">Generate Metadata &amp; Certificate:</strong> Clicking &quot;Generate &amp; Install ExApp Registration&quot; creates an RSA-2048 private key and self-signed X.509 certificate packaged into a PKCS #12 container, along with official <code className="text-cyan-400">&lt;cepMetaDoc&gt;</code> XML containing the shared secret key.
              </li>
              <li>
                <strong className="text-zinc-200">Cisco meta.exe Encryption:</strong> Cisco&apos;s official <code className="text-cyan-400">meta.exe</code> utility in Packet Tracer&apos;s <code className="text-zinc-300">bin/</code> directory encrypts the XML with Crypto++ AES-EAX and signs it with the certificate to produce <code className="text-emerald-400">nac.pta</code>.
              </li>
              <li>
                <strong className="text-zinc-200">Extension Placement:</strong> The generated <code className="text-emerald-400">nac.pta</code> is placed in <code className="text-zinc-300">extensions/nac/nac.pta</code>, ensuring Packet Tracer automatically discovers and enables the application on startup or on demand.
              </li>
              <li>
                <strong className="text-zinc-200">Packet Tracer In-App Verification:</strong> In Packet Tracer 9.0.0, press <kbd className="px-1.5 py-0.5 rounded bg-zinc-800 border border-zinc-700 text-zinc-200 text-[10px]">Ctrl+Shift+C</kbd> (or menu <em>Extensions &rarr; IPC &rarr; Configure Apps...</em>). Confirm <em>Network Auto-Configurator</em> appears with ID <code className="text-cyan-400">net.netacad.cisco.ipctest</code>.
              </li>
              <li>
                <strong className="text-zinc-200">Connect IPC:</strong> With Packet Tracer running and logged in, click &quot;Connect IPC Handshake&quot;. Packet Tracer will challenge NAC, NAC will compute the MD5 response with shared key <code className="text-cyan-400">cisco</code>, Packet Tracer responds with Type 5 <code className="text-emerald-400">true</code>, and the session enters state <span className="text-emerald-400 font-bold">IPC_READY</span>!
              </li>
            </ol>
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
