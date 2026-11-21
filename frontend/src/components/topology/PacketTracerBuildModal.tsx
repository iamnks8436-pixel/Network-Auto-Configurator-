import React, { useState, useEffect, useCallback } from 'react';
import {
  Boxes,
  Zap,
  CheckCircle2,
  XCircle,
  AlertCircle,
  AlertTriangle,
  Loader2,
  RefreshCw,
  X,
  ExternalLink,
  StopCircle,
  ArrowRight,
  Cable,
  Settings2,
  Terminal,
  ShieldAlert,
  ChevronRight,
} from 'lucide-react';
import type { Project } from '../../types/project';
import type {
  PTMPDeviceBuildPreviewResponse,
  PTMPDeviceBuildStatusResponse,
  PTMPLinkBuildPreviewResponse,
  PTMPLinkBuildStatusResponse,
  PTMPConfigPreviewResponse,
  PTMPConfigStatusResponse,
  PTMPIpcStatusResponse,
} from '../../types/packet_tracer';
import {
  previewDeviceBuild,
  executeDeviceBuild,
  getDeviceBuildStatus,
  cancelDeviceBuild,
  previewLinkBuild,
  executeLinkBuild,
  getLinkBuildStatus,
  cancelLinkBuild,
  previewConfiguration,
  applyConfiguration,
  getConfigurationStatus,
  cancelConfiguration,
  getIpcStatus,
} from '../../api/packet_tracer';

interface PacketTracerBuildModalProps {
  isOpen: boolean;
  onClose: () => void;
  project: Project | null;
  onNavigateToSettings?: () => void;
}

export const PacketTracerBuildModal: React.FC<PacketTracerBuildModalProps> = ({
  isOpen,
  onClose,
  project,
  onNavigateToSettings,
}) => {
  const [activeTab, setActiveTab] = useState<'devices' | 'links' | 'configuration'>('devices');
  const [ipcStatus, setIpcStatus] = useState<PTMPIpcStatusResponse | null>(null);

  // Device Creation State (Task 08)
  const [preview, setPreview] = useState<PTMPDeviceBuildPreviewResponse | null>(null);
  const [buildStatus, setBuildStatus] = useState<PTMPDeviceBuildStatusResponse | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState<boolean>(false);
  const [isExecuting, setIsExecuting] = useState<boolean>(false);
  const [isCancelling, setIsCancelling] = useState<boolean>(false);
  const [autoRename, setAutoRename] = useState<boolean>(true);
  const [retryFailedOnly, setRetryFailedOnly] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Cable & Link Creation State (Task 09)
  const [linkPreview, setLinkPreview] = useState<PTMPLinkBuildPreviewResponse | null>(null);
  const [linkBuildStatus, setLinkBuildStatus] = useState<PTMPLinkBuildStatusResponse | null>(null);
  const [isLoadingLinkPreview, setIsLoadingLinkPreview] = useState<boolean>(false);
  const [isExecutingLinks, setIsExecutingLinks] = useState<boolean>(false);
  const [isCancellingLinks, setIsCancellingLinks] = useState<boolean>(false);
  const [autoCableType, setAutoCableType] = useState<boolean>(true);
  const [retryFailedLinksOnly, setRetryFailedLinksOnly] = useState<boolean>(false);
  const [linkErrorMessage, setLinkErrorMessage] = useState<string | null>(null);

  // Network Configuration State (Task 10)
  const [configPreview, setConfigPreview] = useState<PTMPConfigPreviewResponse | null>(null);
  const [configStatus, setConfigStatus] = useState<PTMPConfigStatusResponse | null>(null);
  const [isLoadingConfigPreview, setIsLoadingConfigPreview] = useState<boolean>(false);
  const [isExecutingConfig, setIsExecutingConfig] = useState<boolean>(false);
  const [isCancellingConfig, setIsCancellingConfig] = useState<boolean>(false);
  const [generateAddressing, setGenerateAddressing] = useState<boolean>(true);
  const [saveToStartup, setSaveToStartup] = useState<boolean>(true);
  const [retryFailedConfigOnly, setRetryFailedConfigOnly] = useState<boolean>(false);
  const [configErrorMessage, setConfigErrorMessage] = useState<string | null>(null);
  const [selectedDeviceForLogs, setSelectedDeviceForLogs] = useState<string | null>(null);
  const [showApplyConfirm, setShowApplyConfirm] = useState<boolean>(false);
  const [configSubTab, setConfigSubTab] = useState<'addressing' | 'routing' | 'vlans' | 'commands'>('addressing');

  // Fetch status and device preview
  const fetchStatusAndPreview = useCallback(async () => {
    if (!project?.id) return;
    setIsLoadingPreview(true);
    setErrorMessage(null);
    try {
      const ipc = await getIpcStatus();
      setIpcStatus(ipc);

      const prev = await previewDeviceBuild(project.id);
      setPreview(prev);

      try {
        const pastStatus = await getDeviceBuildStatus(project.id);
        if (pastStatus && pastStatus.status !== 'idle') {
          setBuildStatus(pastStatus);
        }
      } catch {
        // No past status
      }
    } catch (err: any) {
      console.error('Error fetching device preview:', err);
      setErrorMessage(err.message || 'Failed to generate device build preview');
    } finally {
      setIsLoadingPreview(false);
    }
  }, [project?.id]);

  // Fetch link preview
  const fetchLinkPreview = useCallback(async () => {
    if (!project?.id) return;
    setIsLoadingLinkPreview(true);
    setLinkErrorMessage(null);
    try {
      const ipc = await getIpcStatus();
      setIpcStatus(ipc);

      const lPrev = await previewLinkBuild(project.id);
      setLinkPreview(lPrev);

      try {
        const pastLStatus = await getLinkBuildStatus(project.id);
        if (pastLStatus && pastLStatus.status !== 'idle') {
          setLinkBuildStatus(pastLStatus);
        }
      } catch {
        // No past status
      }
    } catch (err: any) {
      console.error('Error fetching link preview:', err);
      setLinkErrorMessage(err.message || 'Failed to generate link build preview');
    } finally {
      setIsLoadingLinkPreview(false);
    }
  }, [project?.id]);

  // Fetch config preview
  const fetchConfigPreview = useCallback(async () => {
    if (!project?.id) return;
    setIsLoadingConfigPreview(true);
    setConfigErrorMessage(null);
    try {
      const ipc = await getIpcStatus();
      setIpcStatus(ipc);

      const cPrev = await previewConfiguration(project.id, {
        generate_missing_addressing: generateAddressing,
        save_to_startup: saveToStartup,
      });
      setConfigPreview(cPrev);

      try {
        const pastCStatus = await getConfigurationStatus(project.id);
        if (pastCStatus && pastCStatus.status !== 'idle') {
          setConfigStatus(pastCStatus);
        }
      } catch {
        // No past status
      }
    } catch (err: any) {
      console.error('Error fetching configuration preview:', err);
      setConfigErrorMessage(err.message || 'Failed to generate configuration preview');
    } finally {
      setIsLoadingConfigPreview(false);
    }
  }, [project?.id, generateAddressing, saveToStartup]);

  useEffect(() => {
    if (isOpen && project?.id) {
      fetchStatusAndPreview();
      fetchLinkPreview();
      fetchConfigPreview();
    }
  }, [isOpen, project?.id, fetchStatusAndPreview, fetchLinkPreview, fetchConfigPreview]);

  // Handle building devices
  const handleStartBuild = async () => {
    if (!project?.id) return;
    setIsExecuting(true);
    setErrorMessage(null);

    try {
      const response = await executeDeviceBuild(project.id, {
        auto_rename: autoRename,
        retry_failed_only: retryFailedOnly,
      });
      setBuildStatus(response);
      fetchLinkPreview();
      fetchConfigPreview();
    } catch (err: any) {
      console.error('Build execution failed:', err);
      setErrorMessage(err.message || 'Failed to execute device creation');
    } finally {
      setIsExecuting(false);
    }
  };

  // Handle cancel build devices
  const handleCancelBuild = async () => {
    if (!project?.id) return;
    setIsCancelling(true);
    try {
      await cancelDeviceBuild(project.id);
      const updated = await getDeviceBuildStatus(project.id);
      setBuildStatus(updated);
    } catch (err: any) {
      console.error('Failed to cancel build:', err);
    } finally {
      setIsCancelling(false);
    }
  };

  // Handle building links
  const handleStartLinkBuild = async () => {
    if (!project?.id) return;
    setIsExecutingLinks(true);
    setLinkErrorMessage(null);

    try {
      const response = await executeLinkBuild(project.id, {
        auto_cable_type: autoCableType,
        retry_failed_only: retryFailedLinksOnly,
      });
      setLinkBuildStatus(response);
      fetchConfigPreview();
    } catch (err: any) {
      console.error('Link build execution failed:', err);
      setLinkErrorMessage(err.message || 'Failed to execute link creation');
    } finally {
      setIsExecutingLinks(false);
    }
  };

  // Handle cancel build links
  const handleCancelLinkBuild = async () => {
    if (!project?.id) return;
    setIsCancellingLinks(true);
    try {
      await cancelLinkBuild(project.id);
      const updated = await getLinkBuildStatus(project.id);
      setLinkBuildStatus(updated);
    } catch (err: any) {
      console.error('Failed to cancel link build:', err);
    } finally {
      setIsCancellingLinks(false);
    }
  };

  // Handle applying configuration
  const handleApplyConfig = async () => {
    if (!project?.id) return;
    setShowApplyConfirm(false);
    setIsExecutingConfig(true);
    setConfigErrorMessage(null);

    try {
      const response = await applyConfiguration(project.id, {
        generate_missing_addressing: generateAddressing,
        save_to_startup: saveToStartup,
        retry_failed_only: retryFailedConfigOnly,
      });
      setConfigStatus(response);
    } catch (err: any) {
      console.error('Configuration execution failed:', err);
      setConfigErrorMessage(err.message || 'Failed to apply network configuration');
    } finally {
      setIsExecutingConfig(false);
    }
  };

  // Handle cancel configuration
  const handleCancelConfig = async () => {
    if (!project?.id) return;
    setIsCancellingConfig(true);
    try {
      await cancelConfiguration(project.id);
      const updated = await getConfigurationStatus(project.id);
      setConfigStatus(updated);
    } catch (err: any) {
      console.error('Failed to cancel configuration:', err);
    } finally {
      setIsCancellingConfig(false);
    }
  };

  if (!isOpen) return null;

  const isIpcReady = ipcStatus?.state === 'IPC_READY';
  const displayDeviceItems = buildStatus?.devices || preview?.devices || [];
  const displayLinkItems = linkBuildStatus?.links || linkPreview?.links || [];
  const displayConfigDevices = configStatus?.devices || configPreview?.devices || [];

  const getCableBadgeClass = (cableType: string) => {
    switch (cableType.toLowerCase()) {
      case 'straight':
      case 'ethernet_straight':
        return 'bg-blue-950/60 border-blue-800/40 text-blue-300';
      case 'crossover':
      case 'ethernet_cross':
        return 'bg-amber-950/60 border-amber-800/40 text-amber-300';
      case 'fiber':
      case 'fiber_singlemode':
      case 'fiber_multimode':
        return 'bg-purple-950/60 border-purple-800/40 text-purple-300';
      case 'serial':
        return 'bg-rose-950/60 border-rose-800/40 text-rose-300';
      default:
        return 'bg-zinc-800/60 border-zinc-700/40 text-zinc-300';
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="relative w-full max-w-5xl bg-[#0e0e13] border border-[#242432] rounded-xl shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-[#20202d] bg-[#12121a] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-emerald-950/60 border border-emerald-700/50 flex items-center justify-center text-emerald-400">
              <Boxes className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-semibold font-mono text-zinc-100">
                  Cisco Packet Tracer 9.0.0 Automation Engine
                </h3>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-950/70 border border-emerald-800/40 text-emerald-300">
                  PTMP IPC
                </span>
              </div>
              <p className="text-xs text-zinc-400 mt-0.5">
                Automatically instantiate devices, connect cables, and apply network configurations in Packet Tracer.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* IPC State Badge */}
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-mono border ${
                isIpcReady
                  ? 'bg-emerald-950/40 border-emerald-800/50 text-emerald-300'
                  : 'bg-amber-950/40 border-amber-800/50 text-amber-300'
              }`}
            >
              <div
                className={`w-2 h-2 rounded-full ${
                  isIpcReady ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'
                }`}
              />
              <span>{isIpcReady ? 'IPC Ready (Port 39000)' : 'IPC Not Connected'}</span>
            </div>

            <button
              onClick={onClose}
              className="p-1.5 text-zinc-400 hover:text-zinc-200 hover:bg-[#1a1a24] rounded-lg transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Tab Selector */}
        <div className="px-6 bg-[#0f0f16] border-b border-[#1c1c28] flex items-center gap-4 shrink-0">
          <button
            onClick={() => setActiveTab('devices')}
            className={`flex items-center gap-2 py-3 px-1 border-b-2 text-xs font-mono font-medium transition-colors ${
              activeTab === 'devices'
                ? 'border-emerald-500 text-emerald-400'
                : 'border-transparent text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <Boxes className="w-3.5 h-3.5" />
            <span>1. Devices ({displayDeviceItems.length})</span>
            {buildStatus?.status === 'completed' && (
              <span className="px-1.5 py-0.2 rounded text-[10px] bg-emerald-950 border border-emerald-800/50 text-emerald-300">
                Created
              </span>
            )}
          </button>

          <button
            onClick={() => setActiveTab('links')}
            className={`flex items-center gap-2 py-3 px-1 border-b-2 text-xs font-mono font-medium transition-colors ${
              activeTab === 'links'
                ? 'border-emerald-500 text-emerald-400'
                : 'border-transparent text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <Cable className="w-3.5 h-3.5" />
            <span>2. Cables & Links ({displayLinkItems.length})</span>
            {linkBuildStatus?.status === 'completed' && (
              <span className="px-1.5 py-0.2 rounded text-[10px] bg-emerald-950 border border-emerald-800/50 text-emerald-300">
                Connected
              </span>
            )}
          </button>

          <button
            onClick={() => setActiveTab('configuration')}
            className={`flex items-center gap-2 py-3 px-1 border-b-2 text-xs font-mono font-medium transition-colors ${
              activeTab === 'configuration'
                ? 'border-emerald-500 text-emerald-400'
                : 'border-transparent text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <Settings2 className="w-3.5 h-3.5" />
            <span>3. Configuration ({displayConfigDevices.length})</span>
            {configStatus?.status === 'completed' && (
              <span className="px-1.5 py-0.2 rounded text-[10px] bg-emerald-950 border border-emerald-800/50 text-emerald-300">
                Configured
              </span>
            )}
          </button>
        </div>

        {/* Modal Content */}
        <div className="p-6 overflow-y-auto space-y-5 flex-1">
          {/* IPC Not Connected Warning Banner */}
          {!isIpcReady && (
            <div className="p-3.5 rounded-lg bg-amber-950/30 border border-amber-800/50 flex items-start gap-3">
              <AlertCircle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
              <div className="flex-1">
                <h4 className="text-xs font-semibold text-amber-200">
                  PTMP IPC Session Not Ready
                </h4>
                <p className="text-xs text-amber-300/80 mt-0.5 leading-relaxed">
                  Cisco Packet Tracer 9.0.0 must be launched and authenticated before creating devices or executing configurations.
                  Open the Settings panel to start Packet Tracer and initiate the authenticated PTMP handshake.
                </p>
                {onNavigateToSettings && (
                  <button
                    onClick={() => {
                      onClose();
                      onNavigateToSettings();
                    }}
                    className="mt-2 inline-flex items-center gap-1 px-2.5 py-1 rounded bg-amber-900/40 hover:bg-amber-900/60 border border-amber-700/50 text-xs font-mono text-amber-200 transition-colors"
                  >
                    <span>Configure IPC in Settings</span>
                    <ExternalLink className="w-3 h-3" />
                  </button>
                )}
              </div>
            </div>
          )}

          {/* TAB 1: DEVICES */}
          {activeTab === 'devices' && (
            <>
              {errorMessage && (
                <div className="p-3.5 rounded-lg bg-rose-950/40 border border-rose-800/50 flex items-start gap-3">
                  <XCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <h4 className="text-xs font-semibold text-rose-200">Execution Error</h4>
                    <p className="text-xs text-rose-300/90 mt-0.5 font-mono">{errorMessage}</p>
                  </div>
                </div>
              )}

              <div className="p-4 rounded-lg bg-[#12121a] border border-[#20202c] flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-6">
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={autoRename}
                      onChange={(e) => setAutoRename(e.target.checked)}
                      disabled={isExecuting}
                      className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                    />
                    <span className="text-xs text-zinc-300 font-mono">
                      Auto-Rename to UNTM Hostname
                    </span>
                  </label>

                  {buildStatus && buildStatus.failed_count > 0 && (
                    <label className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={retryFailedOnly}
                        onChange={(e) => setRetryFailedOnly(e.target.checked)}
                        disabled={isExecuting}
                        className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                      />
                      <span className="text-xs text-zinc-300 font-mono">
                        Retry Failed Devices Only ({buildStatus.failed_count})
                      </span>
                    </label>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={fetchStatusAndPreview}
                    disabled={isLoadingPreview || isExecuting}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#181822] hover:bg-[#20202e] border border-[#262636] text-xs font-mono text-zinc-300 transition-colors disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isLoadingPreview ? 'animate-spin' : ''}`} />
                    <span>Refresh Plan</span>
                  </button>
                </div>
              </div>

              {buildStatus && (
                <div className="p-4 rounded-lg bg-[#111118] border border-[#20202c] space-y-3">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <div className="flex items-center gap-2">
                      <span className="text-zinc-400">Build Status:</span>
                      <span
                        className={`font-bold px-2 py-0.5 rounded text-[11px] uppercase ${
                          buildStatus.status === 'completed'
                            ? 'bg-emerald-950/80 text-emerald-300 border border-emerald-800/40'
                            : buildStatus.status === 'partial'
                            ? 'bg-amber-950/80 text-amber-300 border border-amber-800/40'
                            : buildStatus.status === 'failed'
                            ? 'bg-rose-950/80 text-rose-300 border border-rose-800/40'
                            : buildStatus.status === 'cancelled'
                            ? 'bg-zinc-800 text-zinc-300'
                            : 'bg-cyan-950/80 text-cyan-300 border border-cyan-800/40 animate-pulse'
                        }`}
                      >
                        {buildStatus.status}
                      </span>
                    </div>

                    <div className="flex items-center gap-3 text-zinc-400">
                      <span>
                        Created: <strong className="text-emerald-400">{buildStatus.created_count}</strong>
                      </span>
                      {buildStatus.failed_count > 0 && (
                        <span>
                          Failed: <strong className="text-rose-400">{buildStatus.failed_count}</strong>
                        </span>
                      )}
                      <span>
                        Total: <strong className="text-zinc-200">{buildStatus.total_devices}</strong>
                      </span>
                    </div>
                  </div>

                  <div className="w-full bg-[#1c1c28] rounded-full h-2 overflow-hidden flex">
                    <div
                      className="bg-emerald-500 transition-all duration-300"
                      style={{
                        width: `${
                          buildStatus.total_devices > 0
                            ? (buildStatus.created_count / buildStatus.total_devices) * 100
                            : 0
                        }%`,
                      }}
                    />
                    <div
                      className="bg-rose-500 transition-all duration-300"
                      style={{
                        width: `${
                          buildStatus.total_devices > 0
                            ? (buildStatus.failed_count / buildStatus.total_devices) * 100
                            : 0
                        }%`,
                      }}
                    />
                  </div>

                  <p className="text-xs text-zinc-400 font-mono">{buildStatus.message}</p>
                </div>
              )}

              <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
                <div className="px-4 py-2.5 bg-[#14141d] border-b border-[#20202c] flex items-center justify-between">
                  <span className="text-xs font-mono font-bold text-zinc-300 uppercase">
                    Device Creation Plan ({displayDeviceItems.length} Devices)
                  </span>
                </div>

                <div className="overflow-x-auto max-h-64 overflow-y-auto">
                  <table className="w-full text-left border-collapse text-xs font-mono">
                    <thead>
                      <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                        <th className="py-2.5 px-4 font-normal">UNTM Device</th>
                        <th className="py-2.5 px-4 font-normal">Role</th>
                        <th className="py-2.5 px-4 font-normal">PT Model</th>
                        <th className="py-2.5 px-4 font-normal">Canvas (X, Y)</th>
                        <th className="py-2.5 px-4 font-normal">Packet Tracer Name</th>
                        <th className="py-2.5 px-4 font-normal text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1a1a24]">
                      {displayDeviceItems.map((item) => (
                        <tr key={item.untm_device_id} className="hover:bg-[#14141e] transition-colors">
                          <td className="py-2.5 px-4 text-zinc-200 font-medium">
                            {item.untm_hostname}
                          </td>
                          <td className="py-2.5 px-4">
                            <span className="px-1.5 py-0.5 rounded text-[10px] bg-[#181824] border border-[#262638] text-zinc-400 uppercase">
                              {item.untm_role}
                            </span>
                          </td>
                          <td className="py-2.5 px-4 text-emerald-400 font-bold">
                            {item.pt_model_name}
                          </td>
                          <td className="py-2.5 px-4 text-zinc-400">
                            ({Math.round(item.x)}, {Math.round(item.y)})
                          </td>
                          <td className="py-2.5 px-4 text-zinc-300">
                            {item.pt_final_name || item.pt_assigned_name ? (
                              <span className="text-emerald-300 font-semibold">
                                {item.pt_final_name || item.pt_assigned_name}
                              </span>
                            ) : (
                              <span className="text-zinc-600 italic">Not created yet</span>
                            )}
                          </td>
                          <td className="py-2.5 px-4 text-right">
                            {item.status === 'success' ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-emerald-950/60 border border-emerald-800/40 text-emerald-300">
                                <CheckCircle2 className="w-3 h-3" />
                                Created
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-[#1a1a24] text-zinc-500">
                                {item.status}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {/* TAB 2: CABLES & LINKS */}
          {activeTab === 'links' && (
            <>
              {linkPreview && !linkPreview.devices_ready && (
                <div className="p-3.5 rounded-lg bg-amber-950/30 border border-amber-800/50 flex items-start gap-3">
                  <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <h4 className="text-xs font-semibold text-amber-200">
                      Devices Missing in Packet Tracer
                    </h4>
                    <p className="text-xs text-amber-300/80 mt-0.5 leading-relaxed">
                      Links cannot be connected because one or more required devices do not exist on the canvas. Build devices first.
                    </p>
                    <button
                      onClick={() => setActiveTab('devices')}
                      className="mt-2 inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-amber-900/40 hover:bg-amber-900/60 border border-amber-700/50 text-xs font-mono text-amber-200 transition-colors"
                    >
                      <ArrowRight className="w-3.5 h-3.5" />
                      <span>Switch to Devices Tab</span>
                    </button>
                  </div>
                </div>
              )}

              {linkErrorMessage && (
                <div className="p-3.5 rounded-lg bg-rose-950/40 border border-rose-800/50 flex items-start gap-3">
                  <XCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <h4 className="text-xs font-semibold text-rose-200">Cable Build Error</h4>
                    <p className="text-xs text-rose-300/90 mt-0.5 font-mono">{linkErrorMessage}</p>
                  </div>
                </div>
              )}

              <div className="p-4 rounded-lg bg-[#12121a] border border-[#20202c] flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-6">
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={autoCableType}
                      onChange={(e) => setAutoCableType(e.target.checked)}
                      disabled={isExecutingLinks}
                      className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                    />
                    <span className="text-xs text-zinc-300 font-mono">
                      Auto-Select Cable Type (Straight / Cross / Fiber / Serial)
                    </span>
                  </label>

                  {linkBuildStatus && linkBuildStatus.failed_count > 0 && (
                    <label className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={retryFailedLinksOnly}
                        onChange={(e) => setRetryFailedLinksOnly(e.target.checked)}
                        disabled={isExecutingLinks}
                        className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                      />
                      <span className="text-xs text-zinc-300 font-mono">
                        Retry Failed Links Only ({linkBuildStatus.failed_count})
                      </span>
                    </label>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={fetchLinkPreview}
                    disabled={isLoadingLinkPreview || isExecutingLinks}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#181822] hover:bg-[#20202e] border border-[#262636] text-xs font-mono text-zinc-300 transition-colors disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isLoadingLinkPreview ? 'animate-spin' : ''}`} />
                    <span>Refresh Links</span>
                  </button>
                </div>
              </div>

              {linkBuildStatus && (
                <div className="p-4 rounded-lg bg-[#111118] border border-[#20202c] space-y-3">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="text-zinc-400">
                      Connected: <strong className="text-emerald-400">{linkBuildStatus.created_count}</strong> / {linkBuildStatus.total_links}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400 font-mono">{linkBuildStatus.message}</p>
                </div>
              )}

              <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
                <div className="overflow-x-auto max-h-64 overflow-y-auto">
                  <table className="w-full text-left border-collapse text-xs font-mono">
                    <thead>
                      <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                        <th className="py-2.5 px-4 font-normal">Source Device & Port</th>
                        <th className="py-2.5 px-4 font-normal text-center">Link</th>
                        <th className="py-2.5 px-4 font-normal">Destination Device & Port</th>
                        <th className="py-2.5 px-4 font-normal">Cable Type</th>
                        <th className="py-2.5 px-4 font-normal text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1a1a24]">
                      {displayLinkItems.map((item) => (
                        <tr key={item.untm_connection_id} className="hover:bg-[#14141e] transition-colors">
                          <td className="py-2.5 px-4 text-zinc-200">
                            <span className="font-semibold text-emerald-400">{item.source_dev_name}</span>
                            <span className="text-zinc-500 mx-1">:</span>
                            <span className="text-zinc-300">{item.source_port}</span>
                          </td>
                          <td className="py-2.5 px-4 text-center text-zinc-500">&harr;</td>
                          <td className="py-2.5 px-4 text-zinc-200">
                            <span className="font-semibold text-emerald-400">{item.dest_dev_name}</span>
                            <span className="text-zinc-500 mx-1">:</span>
                            <span className="text-zinc-300">{item.dest_port}</span>
                          </td>
                          <td className="py-2.5 px-4">
                            <span className={`px-2 py-0.5 rounded text-[10px] uppercase font-bold border ${getCableBadgeClass(item.cable_type)}`}>
                              {item.cable_type}
                            </span>
                          </td>
                          <td className="py-2.5 px-4 text-right">
                            {item.status === 'success' ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-emerald-950/60 border border-emerald-800/40 text-emerald-300">
                                <CheckCircle2 className="w-3 h-3" />
                                Connected
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-[#1a1a24] text-zinc-500">
                                {item.status}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {/* TAB 3: NETWORK CONFIGURATION (TASK 10) */}
          {activeTab === 'configuration' && (
            <>
              {/* Readiness Checks */}
              {configPreview && (!configPreview.devices_ready || !configPreview.links_ready) && (
                <div className="p-3.5 rounded-lg bg-amber-950/30 border border-amber-800/50 flex items-start gap-3">
                  <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <h4 className="text-xs font-semibold text-amber-200">
                      Topology Build Incomplete
                    </h4>
                    <p className="text-xs text-amber-300/80 mt-0.5 leading-relaxed">
                      Before applying network configurations (IPs, VLANs, Static Routes), both devices and cable links must be created on the Packet Tracer canvas.
                    </p>
                  </div>
                </div>
              )}

              {/* Error Banner */}
              {configErrorMessage && (
                <div className="p-3.5 rounded-lg bg-rose-950/40 border border-rose-800/50 flex items-start gap-3">
                  <XCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <h4 className="text-xs font-semibold text-rose-200">Configuration Error</h4>
                    <p className="text-xs text-rose-300/90 mt-0.5 font-mono">{configErrorMessage}</p>
                  </div>
                </div>
              )}

              {/* Warnings Callout */}
              {configPreview && configPreview.warnings.length > 0 && (
                <div className="p-3 rounded-lg bg-[#14141e] border border-[#222232] space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-mono text-cyan-300">
                    <AlertCircle className="w-3.5 h-3.5" />
                    <span className="font-semibold">Planning Notices & Addressing Info:</span>
                  </div>
                  <ul className="list-disc list-inside text-[11px] font-mono text-zinc-400 space-y-0.5 pl-2 max-h-20 overflow-y-auto">
                    {configPreview.warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Options Bar */}
              <div className="p-4 rounded-lg bg-[#12121a] border border-[#20202c] flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-6">
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={generateAddressing}
                      onChange={(e) => setGenerateAddressing(e.target.checked)}
                      disabled={isExecutingConfig}
                      className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                    />
                    <span className="text-xs text-zinc-300 font-mono">
                      Generate Structured Subnet Plan (if UNTM lacks IPs)
                    </span>
                  </label>

                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={saveToStartup}
                      onChange={(e) => setSaveToStartup(e.target.checked)}
                      disabled={isExecutingConfig}
                      className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                    />
                    <span className="text-xs text-zinc-300 font-mono">
                      Save to NVRAM (write memory)
                    </span>
                  </label>

                  {configStatus && configStatus.failed_count > 0 && (
                    <label className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={retryFailedConfigOnly}
                        onChange={(e) => setRetryFailedConfigOnly(e.target.checked)}
                        disabled={isExecutingConfig}
                        className="rounded bg-[#1a1a24] border-[#2e2e40] text-emerald-500 focus:ring-0"
                      />
                      <span className="text-xs text-zinc-300 font-mono">
                        Retry Failed Devices Only ({configStatus.failed_count})
                      </span>
                    </label>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={fetchConfigPreview}
                    disabled={isLoadingConfigPreview || isExecutingConfig}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#181822] hover:bg-[#20202e] border border-[#262636] text-xs font-mono text-zinc-300 transition-colors disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isLoadingConfigPreview ? 'animate-spin' : ''}`} />
                    <span>Refresh Plan</span>
                  </button>
                </div>
              </div>

              {/* Progress Status Bar */}
              {configStatus && (
                <div className="p-4 rounded-lg bg-[#111118] border border-[#20202c] space-y-3">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <div className="flex items-center gap-2">
                      <span className="text-zinc-400">Configuration Status:</span>
                      <span
                        className={`font-bold px-2 py-0.5 rounded text-[11px] uppercase ${
                          configStatus.status === 'completed'
                            ? 'bg-emerald-950/80 text-emerald-300 border border-emerald-800/40'
                            : configStatus.status === 'partial'
                            ? 'bg-amber-950/80 text-amber-300 border border-amber-800/40'
                            : configStatus.status === 'failed'
                            ? 'bg-rose-950/80 text-rose-300 border border-rose-800/40'
                            : configStatus.status === 'cancelled'
                            ? 'bg-zinc-800 text-zinc-300'
                            : 'bg-cyan-950/80 text-cyan-300 border border-cyan-800/40 animate-pulse'
                        }`}
                      >
                        {configStatus.status}
                      </span>
                    </div>

                    <div className="flex items-center gap-3 text-zinc-400">
                      <span>
                        Configured: <strong className="text-emerald-400">{configStatus.configured_count}</strong>
                      </span>
                      {configStatus.failed_count > 0 && (
                        <span>
                          Failed: <strong className="text-rose-400">{configStatus.failed_count}</strong>
                        </span>
                      )}
                      <span>
                        Total: <strong className="text-zinc-200">{configStatus.total_devices}</strong>
                      </span>
                    </div>
                  </div>

                  <div className="w-full bg-[#1c1c28] rounded-full h-2 overflow-hidden flex">
                    <div
                      className="bg-emerald-500 transition-all duration-300"
                      style={{
                        width: `${
                          configStatus.total_devices > 0
                            ? (configStatus.configured_count / configStatus.total_devices) * 100
                            : 0
                        }%`,
                      }}
                    />
                    <div
                      className="bg-rose-500 transition-all duration-300"
                      style={{
                        width: `${
                          configStatus.total_devices > 0
                            ? (configStatus.failed_count / configStatus.total_devices) * 100
                            : 0
                        }%`,
                      }}
                    />
                  </div>

                  <p className="text-xs text-zinc-400 font-mono">{configStatus.message}</p>
                </div>
              )}

              {/* Sub-Tabs for Configuration Views */}
              <div className="border-b border-[#20202d] flex items-center gap-3 text-xs font-mono">
                <button
                  onClick={() => setConfigSubTab('addressing')}
                  className={`pb-2 px-1 border-b-2 font-medium transition-colors ${
                    configSubTab === 'addressing'
                      ? 'border-emerald-500 text-emerald-400'
                      : 'border-transparent text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  IPv4 Addressing Table
                </button>
                <button
                  onClick={() => setConfigSubTab('routing')}
                  className={`pb-2 px-1 border-b-2 font-medium transition-colors ${
                    configSubTab === 'routing'
                      ? 'border-emerald-500 text-emerald-400'
                      : 'border-transparent text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  Static Routing Table
                </button>
                <button
                  onClick={() => setConfigSubTab('vlans')}
                  className={`pb-2 px-1 border-b-2 font-medium transition-colors ${
                    configSubTab === 'vlans'
                      ? 'border-emerald-500 text-emerald-400'
                      : 'border-transparent text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  VLAN & Port Modes
                </button>
                <button
                  onClick={() => setConfigSubTab('commands')}
                  className={`pb-2 px-1 border-b-2 font-medium transition-colors ${
                    configSubTab === 'commands'
                      ? 'border-emerald-500 text-emerald-400'
                      : 'border-transparent text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  Cisco IOS CLI & Logs
                </button>
              </div>

              {/* Sub-Tab 1: IPv4 Addressing Table */}
              {configSubTab === 'addressing' && (
                <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
                  <div className="overflow-x-auto max-h-64 overflow-y-auto">
                    <table className="w-full text-left border-collapse text-xs font-mono">
                      <thead>
                        <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                          <th className="py-2.5 px-4 font-normal">Device</th>
                          <th className="py-2.5 px-4 font-normal">Port</th>
                          <th className="py-2.5 px-4 font-normal">IPv4 Address</th>
                          <th className="py-2.5 px-4 font-normal">Subnet Mask</th>
                          <th className="py-2.5 px-4 font-normal">Default Gateway</th>
                          <th className="py-2.5 px-4 font-normal">Mode</th>
                          <th className="py-2.5 px-4 font-normal text-right">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1a1a24]">
                        {displayConfigDevices.flatMap((dev) =>
                          dev.interfaces.map((ifc, idx) => (
                            <tr key={`${dev.untm_device_id}_${idx}`} className="hover:bg-[#14141e] transition-colors">
                              <td className="py-2 px-4 text-emerald-400 font-semibold">{dev.pt_device_name}</td>
                              <td className="py-2 px-4 text-zinc-200">{ifc.port_name}</td>
                              <td className="py-2 px-4 text-cyan-300 font-bold">{ifc.ip_address || '—'}</td>
                              <td className="py-2 px-4 text-zinc-400">{ifc.subnet_mask || '—'}</td>
                              <td className="py-2 px-4 text-zinc-300">{dev.default_gateway || '—'}</td>
                              <td className="py-2 px-4">
                                <span className="px-1.5 py-0.2 rounded text-[10px] bg-[#181824] border border-[#282838] text-zinc-400 uppercase">
                                  {ifc.port_mode || 'routed'}
                                </span>
                              </td>
                              <td className="py-2 px-4 text-right">
                                {ifc.operational_status === 'up' ? (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded text-[10px] bg-emerald-950/60 border border-emerald-800/40 text-emerald-300">
                                    <CheckCircle2 className="w-3 h-3" />
                                    up/up
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded text-[10px] bg-[#1a1a24] text-zinc-500">
                                    {ifc.status}
                                  </span>
                                )}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Sub-Tab 2: Static Routing Table */}
              {configSubTab === 'routing' && (
                <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
                  <div className="overflow-x-auto max-h-64 overflow-y-auto">
                    <table className="w-full text-left border-collapse text-xs font-mono">
                      <thead>
                        <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                          <th className="py-2.5 px-4 font-normal">Router</th>
                          <th className="py-2.5 px-4 font-normal">Destination Network</th>
                          <th className="py-2.5 px-4 font-normal">Subnet Mask</th>
                          <th className="py-2.5 px-4 font-normal">Next-Hop IP</th>
                          <th className="py-2.5 px-4 font-normal">Description</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1a1a24]">
                        {displayConfigDevices
                          .filter((d) => d.static_routes.length > 0)
                          .flatMap((dev) =>
                            dev.static_routes.map((rt, idx) => (
                              <tr key={`${dev.untm_device_id}_rt_${idx}`} className="hover:bg-[#14141e] transition-colors">
                                <td className="py-2 px-4 text-emerald-400 font-semibold">{dev.pt_device_name}</td>
                                <td className="py-2 px-4 text-cyan-300 font-bold">{rt.network}</td>
                                <td className="py-2 px-4 text-zinc-400">{rt.subnet_mask}</td>
                                <td className="py-2 px-4 text-emerald-300 font-semibold">{rt.next_hop}</td>
                                <td className="py-2 px-4 text-zinc-500">{rt.description || 'Static Route'}</td>
                              </tr>
                            ))
                          )}
                        {displayConfigDevices.every((d) => d.static_routes.length === 0) && (
                          <tr>
                            <td colSpan={5} className="py-6 text-center text-zinc-500">
                              No static routes required for this topology.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Sub-Tab 3: VLANs & Ports */}
              {configSubTab === 'vlans' && (
                <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
                  <div className="overflow-x-auto max-h-64 overflow-y-auto">
                    <table className="w-full text-left border-collapse text-xs font-mono">
                      <thead>
                        <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                          <th className="py-2.5 px-4 font-normal">Switch</th>
                          <th className="py-2.5 px-4 font-normal">VLAN ID</th>
                          <th className="py-2.5 px-4 font-normal">VLAN Name</th>
                          <th className="py-2.5 px-4 font-normal">Assigned Ports</th>
                          <th className="py-2.5 px-4 font-normal">Management SVI</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1a1a24]">
                        {displayConfigDevices
                          .filter((d) => d.vlans.length > 0)
                          .map((dev) => (
                            <tr key={dev.untm_device_id} className="hover:bg-[#14141e] transition-colors">
                              <td className="py-2.5 px-4 text-emerald-400 font-semibold">{dev.pt_device_name}</td>
                              <td className="py-2.5 px-4 text-cyan-300 font-bold">
                                {dev.vlans.map((v) => v.vlan_id).join(', ')}
                              </td>
                              <td className="py-2.5 px-4 text-zinc-300">
                                {dev.vlans.map((v) => v.name).join(', ')}
                              </td>
                              <td className="py-2.5 px-4 text-zinc-300">
                                {dev.interfaces
                                  .filter((i) => i.port_mode === 'access' || i.port_mode === 'trunk')
                                  .map((i) => `${i.port_name} (${i.port_mode})`)
                                  .join(', ') || 'Default Ports'}
                              </td>
                              <td className="py-2.5 px-4 text-emerald-300">
                                {dev.interfaces.find((i) => i.port_mode === 'svi_management')?.ip_address || '—'}
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Sub-Tab 4: Cisco IOS CLI & Output Logs */}
              {configSubTab === 'commands' && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 h-64">
                  <div className="rounded-lg border border-[#20202c] bg-[#101017] p-2 overflow-y-auto space-y-1">
                    <span className="text-[11px] font-mono text-zinc-400 font-bold uppercase px-2 py-1 block">
                      Target Devices
                    </span>
                    {displayConfigDevices.map((dev) => (
                      <button
                        key={dev.untm_device_id}
                        onClick={() => setSelectedDeviceForLogs(dev.untm_device_id)}
                        className={`w-full text-left px-2.5 py-1.5 rounded text-xs font-mono flex items-center justify-between transition-colors ${
                          selectedDeviceForLogs === dev.untm_device_id
                            ? 'bg-emerald-950/60 border border-emerald-800/40 text-emerald-300'
                            : 'hover:bg-[#14141e] text-zinc-300'
                        }`}
                      >
                        <span className="font-semibold">{dev.pt_device_name}</span>
                        <ChevronRight className="w-3.5 h-3.5 text-zinc-500" />
                      </button>
                    ))}
                  </div>

                  <div className="md:col-span-2 rounded-lg border border-[#20202c] bg-[#0c0c11] p-3 overflow-y-auto font-mono text-[11px]">
                    {selectedDeviceForLogs ? (
                      (() => {
                        const dev = displayConfigDevices.find((d) => d.untm_device_id === selectedDeviceForLogs);
                        if (!dev) return null;
                        return (
                          <div className="space-y-3">
                            <div>
                              <span className="text-zinc-400 font-bold block mb-1">
                                IOS Command Sequence ({dev.commands.length} commands):
                              </span>
                              <pre className="p-2 rounded bg-[#12121a] border border-[#1e1e28] text-emerald-400 overflow-x-auto">
                                {dev.commands.join('\n') || '# No IOS commands required'}
                              </pre>
                            </div>

                            {dev.output_logs && dev.output_logs.length > 0 && (
                              <div>
                                <span className="text-zinc-400 font-bold block mb-1">Packet Tracer Execution Output:</span>
                                <pre className="p-2 rounded bg-[#12121a] border border-[#1e1e28] text-cyan-300 overflow-x-auto whitespace-pre-wrap">
                                  {dev.output_logs.join('\n')}
                                </pre>
                              </div>
                            )}
                          </div>
                        );
                      })()
                    ) : (
                      <div className="h-full flex items-center justify-center text-zinc-500">
                        Select a device on the left to inspect its CLI command blueprint.
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}

          {/* Scope Note Banner */}
          <div className="p-3 rounded-lg bg-[#14141d] border border-[#222230] text-[11px] font-mono text-zinc-400">
            <span className="text-zinc-200 font-semibold">Scope Boundary (Task 10):</span> IPv4 addressing, VLAN assignment, host gateway configuration, and static routing. Dynamic routing protocols (OSPF, EIGRP, BGP), DHCP automation, and ACLs are strictly reserved for subsequent tasks.
          </div>
        </div>

        {/* Modal Footer */}
        <div className="px-6 py-4 border-t border-[#20202d] bg-[#12121a] flex items-center justify-between shrink-0">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-[#181824] hover:bg-[#202030] text-xs font-mono text-zinc-300 transition-colors"
          >
            Close
          </button>

          <div className="flex items-center gap-3">
            {activeTab === 'devices' && (
              <>
                {isExecuting && (
                  <button
                    onClick={handleCancelBuild}
                    disabled={isCancelling}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-mono text-zinc-200 transition-colors"
                  >
                    <StopCircle className="w-4 h-4 text-rose-400" />
                    <span>{isCancelling ? 'Cancelling...' : 'Cancel Build'}</span>
                  </button>
                )}

                <button
                  onClick={handleStartBuild}
                  disabled={!isIpcReady || isExecuting || displayDeviceItems.length === 0}
                  className="flex items-center gap-2 px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-800 disabled:text-zinc-600 text-xs font-mono font-bold text-white shadow-lg shadow-emerald-950/40 transition-all"
                >
                  {isExecuting ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Creating Devices...</span>
                    </>
                  ) : (
                    <>
                      <Zap className="w-4 h-4 text-emerald-200" />
                      <span>
                        {buildStatus && buildStatus.status === 'completed'
                          ? 'Rebuild Devices'
                          : 'Build Devices in Packet Tracer'}
                      </span>
                    </>
                  )}
                </button>
              </>
            )}

            {activeTab === 'links' && (
              <>
                {isExecutingLinks && (
                  <button
                    onClick={handleCancelLinkBuild}
                    disabled={isCancellingLinks}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-mono text-zinc-200 transition-colors"
                  >
                    <StopCircle className="w-4 h-4 text-rose-400" />
                    <span>{isCancellingLinks ? 'Cancelling...' : 'Cancel Link Build'}</span>
                  </button>
                )}

                <button
                  onClick={handleStartLinkBuild}
                  disabled={
                    !isIpcReady ||
                    isExecutingLinks ||
                    displayLinkItems.length === 0 ||
                    (linkPreview !== null && !linkPreview.devices_ready)
                  }
                  className="flex items-center gap-2 px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-800 disabled:text-zinc-600 text-xs font-mono font-bold text-white shadow-lg shadow-emerald-950/40 transition-all"
                >
                  {isExecutingLinks ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Connecting Cables...</span>
                    </>
                  ) : (
                    <>
                      <Cable className="w-4 h-4 text-emerald-200" />
                      <span>
                        {linkBuildStatus && linkBuildStatus.status === 'completed'
                          ? 'Reconnect Cables'
                          : 'Build Cables in Packet Tracer'}
                      </span>
                    </>
                  )}
                </button>
              </>
            )}

            {activeTab === 'configuration' && (
              <>
                {isExecutingConfig && (
                  <button
                    onClick={handleCancelConfig}
                    disabled={isCancellingConfig}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-mono text-zinc-200 transition-colors"
                  >
                    <StopCircle className="w-4 h-4 text-rose-400" />
                    <span>{isCancellingConfig ? 'Cancelling...' : 'Cancel Configuration'}</span>
                  </button>
                )}

                <button
                  onClick={() => setShowApplyConfirm(true)}
                  disabled={
                    !isIpcReady ||
                    isExecutingConfig ||
                    displayConfigDevices.length === 0 ||
                    (configPreview !== null && (!configPreview.devices_ready || !configPreview.links_ready))
                  }
                  className="flex items-center gap-2 px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-800 disabled:text-zinc-600 text-xs font-mono font-bold text-white shadow-lg shadow-emerald-950/40 transition-all"
                >
                  {isExecutingConfig ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Applying Configuration...</span>
                    </>
                  ) : (
                    <>
                      <Terminal className="w-4 h-4 text-emerald-200" />
                      <span>
                        {configStatus && configStatus.status === 'completed'
                          ? 'Reapply Configuration'
                          : 'Apply Network Configuration'}
                      </span>
                    </>
                  )}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Confirmation Modal */}
        {showApplyConfirm && (
          <div className="fixed inset-0 z-60 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
            <div className="w-full max-w-md bg-[#12121a] border border-[#2c2c3c] rounded-xl p-5 space-y-4 shadow-2xl">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-amber-950/60 border border-amber-700/50 flex items-center justify-center text-amber-400">
                  <ShieldAlert className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="text-sm font-semibold font-mono text-zinc-100">
                    Apply Network Configuration
                  </h4>
                  <span className="text-xs text-zinc-400">Confirmation Required</span>
                </div>
              </div>

              <p className="text-xs text-zinc-300 font-mono leading-relaxed">
                This will execute Cisco IOS CLI commands across routers and switches, and apply IPv4 configurations to end hosts in the running Cisco Packet Tracer session.
              </p>

              <div className="p-3 rounded bg-[#161622] border border-[#222232] text-xs font-mono text-zinc-400 space-y-1">
                <div>* Target Devices: <strong>{displayConfigDevices.length}</strong></div>
                <div>* Write Memory: <strong>{saveToStartup ? 'Yes' : 'No'}</strong></div>
                <div>* Addressing Plan: <strong>{generateAddressing ? 'Auto-Structured' : 'Manual'}</strong></div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  onClick={() => setShowApplyConfirm(false)}
                  className="px-3.5 py-1.5 rounded-lg bg-[#1a1a24] hover:bg-[#222232] text-xs font-mono text-zinc-300 transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={handleApplyConfig}
                  className="flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-mono font-bold text-white transition-colors"
                >
                  <Zap className="w-3.5 h-3.5" />
                  <span>Confirm & Apply</span>
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
