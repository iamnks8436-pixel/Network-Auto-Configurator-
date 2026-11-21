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
  Activity,
  Grid,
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
  ConnectivityPreviewResponse,
  ConnectivityStatusResponse,
  ConnectivityTestItem,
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
  previewConnectivity,
  runConnectivity,
  getConnectivityStatus,
  cancelConnectivity,
  retryFailedConnectivity,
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
  const [activeTab, setActiveTab] = useState<'devices' | 'links' | 'configuration' | 'connectivity'>('devices');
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

  // Network Connectivity State (Task 11)
  const [connPreview, setConnPreview] = useState<ConnectivityPreviewResponse | null>(null);
  const [connStatus, setConnStatus] = useState<ConnectivityStatusResponse | null>(null);
  const [isLoadingConnPreview, setIsLoadingConnPreview] = useState<boolean>(false);
  const [isExecutingConn, setIsExecutingConn] = useState<boolean>(false);
  const [isCancellingConn, setIsCancellingConn] = useState<boolean>(false);
  const [includeTraceroute, setIncludeTraceroute] = useState<boolean>(true);
  const [retryFailedConnOnly, setRetryFailedConnOnly] = useState<boolean>(false);
  const [selectedConnCategory, setSelectedConnCategory] = useState<string>('all');
  const [connErrorMessage, setConnErrorMessage] = useState<string | null>(null);
  const [selectedTestItem, setSelectedTestItem] = useState<ConnectivityTestItem | null>(null);
  const [showRunConnConfirm, setShowRunConnConfirm] = useState<boolean>(false);
  const [connSubTab, setConnSubTab] = useState<'matrix' | 'tests' | 'diagnostics'>('matrix');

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

  // Fetch connectivity preview & past results (Task 11)
  const fetchConnectivityPreview = useCallback(async () => {
    if (!project?.id) return;
    setIsLoadingConnPreview(true);
    setConnErrorMessage(null);
    try {
      const ipc = await getIpcStatus();
      setIpcStatus(ipc);

      const connPrev = await previewConnectivity(project.id, includeTraceroute);
      setConnPreview(connPrev);

      try {
        const pastConnStatus = await getConnectivityStatus(project.id);
        if (pastConnStatus && pastConnStatus.status !== 'idle') {
          setConnStatus(pastConnStatus);
        }
      } catch {
        // No past connectivity status
      }
    } catch (err: any) {
      console.error('Error fetching connectivity preview:', err);
      setConnErrorMessage(err.message || 'Failed to generate connectivity preview');
    } finally {
      setIsLoadingConnPreview(false);
    }
  }, [project?.id, includeTraceroute]);

  useEffect(() => {
    if (isOpen && project?.id) {
      fetchStatusAndPreview();
      fetchLinkPreview();
      fetchConfigPreview();
      fetchConnectivityPreview();
    }
  }, [isOpen, project?.id, fetchStatusAndPreview, fetchLinkPreview, fetchConfigPreview, fetchConnectivityPreview]);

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

  // Handle running connectivity validation (Task 11)
  const handleStartConnectivity = async () => {
    if (!project?.id) return;
    setShowRunConnConfirm(false);
    setIsExecutingConn(true);
    setConnErrorMessage(null);

    try {
      const response = await runConnectivity(project.id, {
        retry_failed_only: retryFailedConnOnly,
        include_traceroute: includeTraceroute,
        categories: selectedConnCategory !== 'all' ? [selectedConnCategory] : undefined,
      });
      setConnStatus(response);
    } catch (err: any) {
      console.error('Connectivity validation execution failed:', err);
      setConnErrorMessage(err.message || 'Failed to execute live connectivity tests');
    } finally {
      setIsExecutingConn(false);
    }
  };

  // Handle cancel connectivity testing
  const handleCancelConnectivity = async () => {
    if (!project?.id) return;
    setIsCancellingConn(true);
    try {
      await cancelConnectivity(project.id);
      const updated = await getConnectivityStatus(project.id);
      setConnStatus(updated);
    } catch (err: any) {
      console.error('Failed to cancel connectivity testing:', err);
    } finally {
      setIsCancellingConn(false);
    }
  };

  // Handle retry failed connectivity tests only
  const handleRetryFailedConnectivity = async () => {
    if (!project?.id) return;
    setIsExecutingConn(true);
    setConnErrorMessage(null);
    try {
      const response = await retryFailedConnectivity(project.id, {
        include_traceroute: includeTraceroute,
      });
      setConnStatus(response);
    } catch (err: any) {
      console.error('Retry connectivity tests failed:', err);
      setConnErrorMessage(err.message || 'Failed to retry failed connectivity tests');
    } finally {
      setIsExecutingConn(false);
    }
  };

  if (!isOpen) return null;

  const isIpcReady = ipcStatus?.state === 'IPC_READY';
  const displayDeviceItems = buildStatus?.devices || preview?.devices || [];
  const displayLinkItems = linkBuildStatus?.links || linkPreview?.links || [];
  const displayConfigDevices = configStatus?.devices || configPreview?.devices || [];
  const displayConnTests = connStatus?.tests || connPreview?.tests || [];
  const displayMatrix = connStatus?.matrix || connPreview?.matrix || { device_names: [], cells: [], pass_rate_percent: 0 };
  const displayDiagnostics = connStatus?.device_diagnostics || [];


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

          <button
            onClick={() => setActiveTab('connectivity')}
            className={`flex items-center gap-2 py-3 px-1 border-b-2 text-xs font-mono font-medium transition-colors ${
              activeTab === 'connectivity'
                ? 'border-emerald-500 text-emerald-400'
                : 'border-transparent text-zinc-400 hover:text-zinc-200'
            }`}
          >
            {isLoadingConnPreview ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-zinc-400" />
            ) : (
              <Activity className="w-3.5 h-3.5" />
            )}
            <span>4. Connectivity & Validation ({displayConnTests.length})</span>
            {connStatus && (
              <span
                className={`px-1.5 py-0.2 rounded text-[10px] border ${
                  connStatus.status === 'completed'
                    ? 'bg-emerald-950 border-emerald-800/50 text-emerald-300'
                    : connStatus.status === 'running'
                    ? 'bg-blue-950 border-blue-800/50 text-blue-300 animate-pulse'
                    : connStatus.status === 'partial'
                    ? 'bg-amber-950 border-amber-800/50 text-amber-300'
                    : 'bg-rose-950 border-rose-800/50 text-rose-300'
                }`}
              >
                {connStatus.status === 'completed'
                  ? `${connStatus.pass_rate_percent}% Pass`
                  : connStatus.status === 'running'
                  ? 'Testing...'
                  : connStatus.status === 'partial'
                  ? `${connStatus.passed_count}/${connStatus.total_tests} Pass`
                  : 'Tested'}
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

          {/* Tab 4: Connectivity & Validation (Task 11) */}
          {activeTab === 'connectivity' && (
            <>
              {connErrorMessage && (
                <div className="p-3.5 rounded-lg bg-rose-950/30 border border-rose-800/50 flex items-start gap-3">
                  <XCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <h4 className="text-xs font-semibold text-rose-200">Connectivity Validation Error</h4>
                    <p className="text-xs text-rose-300/80 mt-0.5">{connErrorMessage}</p>
                  </div>
                </div>
              )}

              {/* Health Overview Metric Cards */}
              <div className="grid grid-cols-4 gap-3">
                <div className="p-3 rounded-lg bg-[#12121a] border border-[#20202c]">
                  <span className="text-[11px] font-mono text-zinc-400 block mb-1">Pass Rate</span>
                  <div className="flex items-baseline gap-2">
                    <span className="text-xl font-bold font-mono text-emerald-400">
                      {connStatus ? `${connStatus.pass_rate_percent}%` : '—'}
                    </span>
                    <span className="text-xs font-mono text-zinc-400">
                      ({connStatus ? `${connStatus.passed_count}/${connStatus.total_tests}` : `${displayConnTests.length} planned`})
                    </span>
                  </div>
                  <div className="w-full h-1.5 bg-zinc-800 rounded-full mt-2 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        connStatus?.pass_rate_percent === 100
                          ? 'bg-emerald-500'
                          : connStatus && connStatus.pass_rate_percent > 0
                          ? 'bg-amber-500'
                          : 'bg-rose-500'
                      }`}
                      style={{ width: `${connStatus?.pass_rate_percent || 0}%` }}
                    />
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-[#12121a] border border-[#20202c]">
                  <span className="text-[11px] font-mono text-zinc-400 block mb-1">Test Outcomes</span>
                  <div className="flex items-center gap-3 mt-1 text-xs font-mono">
                    <span className="text-emerald-400 font-bold">
                      {connStatus?.passed_count || 0} Pass
                    </span>
                    <span className="text-rose-400 font-bold">
                      {connStatus?.failed_count || 0} Fail
                    </span>
                    <span className="text-amber-400 font-bold">
                      {connStatus?.timeout_count || 0} Timeout
                    </span>
                  </div>
                  <span className="text-[10px] font-mono text-zinc-500 block mt-2">
                    {displayConnTests.length} Total Verification Tests
                  </span>
                </div>

                <div className="p-3 rounded-lg bg-[#12121a] border border-[#20202c]">
                  <span className="text-[11px] font-mono text-zinc-400 block mb-1">Average RTT Latency</span>
                  <div className="flex items-baseline gap-2">
                    <span className="text-xl font-bold font-mono text-cyan-400">
                      {(() => {
                        const passedTests = displayConnTests.filter((t) => t.status === 'passed' && t.avg_rtt_ms !== null);
                        if (passedTests.length === 0) return '—';
                        const avg = passedTests.reduce((acc, t) => acc + (t.avg_rtt_ms || 0), 0) / passedTests.length;
                        return `${avg.toFixed(1)} ms`;
                      })()}
                    </span>
                    <span className="text-[10px] font-mono text-zinc-500">RTT</span>
                  </div>
                  <span className="text-[10px] font-mono text-zinc-500 block mt-2">
                    Packet Tracer IPC Emulated ICMP
                  </span>
                </div>

                <div className="p-3 rounded-lg bg-[#12121a] border border-[#20202c]">
                  <span className="text-[11px] font-mono text-zinc-400 block mb-1">Operational State</span>
                  <div className="flex items-center gap-2 mt-1">
                    <div
                      className={`w-2.5 h-2.5 rounded-full ${
                        isExecutingConn
                          ? 'bg-blue-400 animate-pulse'
                          : connStatus?.status === 'completed'
                          ? 'bg-emerald-400'
                          : connStatus?.status === 'partial'
                          ? 'bg-amber-400'
                          : 'bg-zinc-600'
                      }`}
                    />
                    <span className="text-xs font-mono font-bold text-zinc-200">
                      {isExecutingConn
                        ? 'Executing Live Tests...'
                        : connStatus?.status === 'completed'
                        ? 'Fully Operational'
                        : connStatus?.status === 'partial'
                        ? 'Partially Operational'
                        : connStatus?.status === 'failed'
                        ? 'Connectivity Failed'
                        : 'Ready to Validate'}
                    </span>
                  </div>
                  <span className="text-[10px] font-mono text-zinc-500 block mt-2">
                    {connStatus?.duration_seconds ? `${connStatus.duration_seconds.toFixed(1)}s elapsed` : 'No run logged'}
                  </span>
                </div>
              </div>

              {/* Controls & Subtab Navigation */}
              <div className="flex items-center justify-between gap-4 p-3 rounded-lg bg-[#12121a] border border-[#1e1e28]">
                {/* Sub-tab Selector */}
                <div className="flex items-center gap-1.5 p-1 rounded-lg bg-[#0a0a0f] border border-[#1c1c28]">
                  <button
                    onClick={() => setConnSubTab('matrix')}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-mono transition-colors ${
                      connSubTab === 'matrix'
                        ? 'bg-emerald-950/80 border border-emerald-700/60 text-emerald-300 font-bold'
                        : 'text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    <Grid className="w-3.5 h-3.5" />
                    <span>NxN Matrix</span>
                  </button>

                  <button
                    onClick={() => setConnSubTab('tests')}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-mono transition-colors ${
                      connSubTab === 'tests'
                        ? 'bg-emerald-950/80 border border-emerald-700/60 text-emerald-300 font-bold'
                        : 'text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    <Activity className="w-3.5 h-3.5" />
                    <span>Test Suite ({displayConnTests.length})</span>
                  </button>

                  <button
                    onClick={() => setConnSubTab('diagnostics')}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-mono transition-colors ${
                      connSubTab === 'diagnostics'
                        ? 'bg-emerald-950/80 border border-emerald-700/60 text-emerald-300 font-bold'
                        : 'text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    <ShieldAlert className="w-3.5 h-3.5" />
                    <span>Diagnostics & Evidence</span>
                  </button>
                </div>

                {/* Filter & Options */}
                <div className="flex items-center gap-4 text-xs font-mono">
                  <div className="flex items-center gap-2">
                    <span className="text-zinc-400">Category:</span>
                    <select
                      value={selectedConnCategory}
                      onChange={(e) => setSelectedConnCategory(e.target.value)}
                      className="bg-[#161622] border border-[#242436] rounded px-2.5 py-1 text-zinc-200 font-mono text-xs focus:outline-none focus:border-emerald-500"
                    >
                      <option value="all">All Categories</option>
                      <option value="default_gateway">Default Gateway</option>
                      <option value="router_p2p">Router P2P</option>
                      <option value="server_reachability">Server Reachability</option>
                      <option value="inter_subnet">Inter-Subnet</option>
                      <option value="local_subnet">Local Subnet</option>
                    </select>
                  </div>

                  <label className="flex items-center gap-2 text-zinc-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={includeTraceroute}
                      onChange={(e) => setIncludeTraceroute(e.target.checked)}
                      disabled={isExecutingConn}
                      className="rounded bg-[#161622] border-zinc-700 text-emerald-500 focus:ring-0"
                    />
                    <span>Include Traceroute</span>
                  </label>

                  <label className="flex items-center gap-2 text-zinc-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={retryFailedConnOnly}
                      onChange={(e) => setRetryFailedConnOnly(e.target.checked)}
                      disabled={isExecutingConn}
                      className="rounded bg-[#161622] border-zinc-700 text-emerald-500 focus:ring-0"
                    />
                    <span>Retry Failed Only</span>
                  </label>
                </div>
              </div>

              {/* Subtab 1: NxN Matrix */}
              {connSubTab === 'matrix' && (
                <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017] p-4">
                  <div className="flex items-center justify-between mb-3 text-xs font-mono">
                    <div className="flex items-center gap-2 text-zinc-300">
                      <Grid className="w-4 h-4 text-emerald-400" />
                      <span className="font-semibold text-zinc-100">NxN Device Communication Matrix</span>
                      <span className="text-zinc-500">({displayMatrix.device_names.length} Nodes)</span>
                    </div>
                    <div className="flex items-center gap-3 text-[11px] text-zinc-400">
                      <div className="flex items-center gap-1.5">
                        <span className="w-3 h-3 rounded bg-emerald-950 border border-emerald-700 inline-block" />
                        <span>Pass</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span className="w-3 h-3 rounded bg-rose-950 border border-rose-700 inline-block" />
                        <span>Fail</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span className="w-3 h-3 rounded bg-amber-950 border border-amber-700 inline-block" />
                        <span>Timeout</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span className="w-3 h-3 rounded bg-[#161622] border border-[#282838] inline-block" />
                        <span>Self / Not Tested</span>
                      </div>
                    </div>
                  </div>

                  {displayMatrix.device_names.length > 0 ? (
                    <div className="overflow-x-auto">
                      <table className="border-collapse text-xs font-mono w-full">
                        <thead>
                          <tr>
                            <th className="p-2 border border-[#1e1e2c] bg-[#14141e] text-zinc-400 text-left">
                              Source \ Target
                            </th>
                            {displayMatrix.device_names.map((name) => (
                              <th
                                key={name}
                                className="p-2 border border-[#1e1e2c] bg-[#14141e] text-zinc-300 text-center font-semibold"
                              >
                                {name}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {displayMatrix.device_names.map((srcName) => (
                            <tr key={srcName}>
                              <td className="p-2 border border-[#1e1e2c] bg-[#12121a] text-zinc-200 font-semibold">
                                {srcName}
                              </td>
                              {displayMatrix.device_names.map((tgtName) => {
                                const cell = displayMatrix.cells.find(
                                  (c) => c.source_device === srcName && c.target_device === tgtName
                                );
                                const isSelf = srcName === tgtName;
                                const cellStatus = cell?.status || 'not_tested';

                                let bgClass = 'bg-[#14141f] text-zinc-600 border-[#1c1c28]';
                                if (isSelf) {
                                  bgClass = 'bg-[#181824] text-zinc-500 border-[#242436]';
                                } else if (cellStatus === 'pass') {
                                  bgClass = 'bg-emerald-950/70 border-emerald-700/60 text-emerald-300 hover:bg-emerald-900/80 cursor-pointer';
                                } else if (cellStatus === 'fail') {
                                  bgClass = 'bg-rose-950/70 border-rose-700/60 text-rose-300 hover:bg-rose-900/80 cursor-pointer';
                                } else if (cellStatus === 'timeout') {
                                  bgClass = 'bg-amber-950/70 border-amber-700/60 text-amber-300 hover:bg-amber-900/80 cursor-pointer';
                                }

                                return (
                                  <td
                                    key={`${srcName}-${tgtName}`}
                                    onClick={() => {
                                      if (cell && !isSelf) {
                                        const matchingTest = displayConnTests.find(
                                          (t) => t.source_device_name === srcName && t.target_device_name === tgtName
                                        );
                                        if (matchingTest) {
                                          setSelectedTestItem(matchingTest);
                                        }
                                      }
                                    }}
                                    className={`p-2 border text-center transition-colors font-mono ${bgClass}`}
                                    title={
                                      isSelf
                                        ? 'Local node'
                                        : cell
                                        ? `${srcName} -> ${tgtName}: ${cellStatus} (${cell.loss_percent || 0}% loss)`
                                        : 'Not tested'
                                    }
                                  >
                                    {isSelf ? (
                                      <span className="text-[10px]">LOCAL</span>
                                    ) : cellStatus === 'pass' ? (
                                      <div className="flex flex-col items-center">
                                        <span className="font-bold">✓</span>
                                        {cell?.rtt_avg_ms !== null && cell?.rtt_avg_ms !== undefined && (
                                          <span className="text-[9px] text-emerald-400/80">
                                            {cell.rtt_avg_ms.toFixed(0)}ms
                                          </span>
                                        )}
                                      </div>
                                    ) : cellStatus === 'fail' ? (
                                      <div className="flex flex-col items-center">
                                        <span className="font-bold">✗</span>
                                        <span className="text-[9px] text-rose-400/80">Fail</span>
                                      </div>
                                    ) : cellStatus === 'timeout' ? (
                                      <div className="flex flex-col items-center">
                                        <span className="font-bold">⏱</span>
                                        <span className="text-[9px] text-amber-400/80">Timeout</span>
                                      </div>
                                    ) : (
                                      <span className="text-zinc-600">·</span>
                                    )}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="py-8 text-center text-zinc-500 font-mono text-xs">
                      Matrix nodes will populate once topology devices are loaded.
                    </div>
                  )}
                </div>
              )}

              {/* Subtab 2: Test Suite Table */}
              {connSubTab === 'tests' && (
                <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
                  <div className="overflow-x-auto max-h-72 overflow-y-auto">
                    <table className="w-full text-left border-collapse text-xs font-mono">
                      <thead>
                        <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                          <th className="py-2.5 px-3 font-normal">Status</th>
                          <th className="py-2.5 px-3 font-normal">Category</th>
                          <th className="py-2.5 px-3 font-normal">Source</th>
                          <th className="py-2.5 px-3 font-normal">Target</th>
                          <th className="py-2.5 px-3 font-normal">Command</th>
                          <th className="py-2.5 px-3 font-normal">Loss %</th>
                          <th className="py-2.5 px-3 font-normal">RTT (ms)</th>
                          <th className="py-2.5 px-3 font-normal">Time</th>
                          <th className="py-2.5 px-3 font-normal text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1a1a24]">
                        {displayConnTests
                          .filter(
                            (t) => selectedConnCategory === 'all' || t.category === selectedConnCategory
                          )
                          .map((test) => (
                            <tr key={test.test_id} className="hover:bg-[#14141e] transition-colors">
                              <td className="py-2 px-3">
                                {test.status === 'passed' ? (
                                  <span className="flex items-center gap-1 text-emerald-400 font-bold">
                                    <CheckCircle2 className="w-3.5 h-3.5" />
                                    <span>Pass</span>
                                  </span>
                                ) : test.status === 'failed' ? (
                                  <span className="flex items-center gap-1 text-rose-400 font-bold">
                                    <XCircle className="w-3.5 h-3.5" />
                                    <span>Fail</span>
                                  </span>
                                ) : test.status === 'timeout' ? (
                                  <span className="flex items-center gap-1 text-amber-400 font-bold">
                                    <AlertTriangle className="w-3.5 h-3.5" />
                                    <span>Timeout</span>
                                  </span>
                                ) : test.status === 'running' ? (
                                  <span className="flex items-center gap-1 text-blue-400 font-bold">
                                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                    <span>Running</span>
                                  </span>
                                ) : (
                                  <span className="text-zinc-500 font-mono">Pending</span>
                                )}
                              </td>
                              <td className="py-2 px-3">
                                <span className="px-1.5 py-0.5 rounded text-[10px] bg-zinc-800 text-zinc-300">
                                  {test.category}
                                </span>
                              </td>
                              <td className="py-2 px-3 text-emerald-300 font-semibold">{test.source_device_name}</td>
                              <td className="py-2 px-3 text-cyan-300 font-semibold">
                                {test.target_device_name} ({test.target_ip})
                              </td>
                              <td className="py-2 px-3 text-zinc-300 font-bold">{test.command}</td>
                              <td className="py-2 px-3 font-mono">
                                <span
                                  className={
                                    test.packet_loss_percent === 0
                                      ? 'text-emerald-400'
                                      : test.packet_loss_percent < 50
                                      ? 'text-amber-400'
                                      : 'text-rose-400'
                                  }
                                >
                                  {test.status !== 'pending' ? `${test.packet_loss_percent}%` : '—'}
                                </span>
                              </td>
                              <td className="py-2 px-3 text-zinc-400">
                                {test.avg_rtt_ms !== null && test.avg_rtt_ms !== undefined
                                  ? `${test.avg_rtt_ms.toFixed(0)} ms`
                                  : '—'}
                              </td>
                              <td className="py-2 px-3 text-zinc-500">
                                {test.duration_seconds > 0 ? `${test.duration_seconds}s` : '—'}
                              </td>
                              <td className="py-2 px-3 text-right">
                                <button
                                  onClick={() => setSelectedTestItem(test)}
                                  disabled={!test.raw_output}
                                  className="px-2 py-1 rounded bg-[#1c1c28] hover:bg-[#252538] text-[10px] text-zinc-300 disabled:opacity-40 disabled:hover:bg-[#1c1c28] transition-colors"
                                >
                                  View Output
                                </button>
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Subtab 3: Diagnostics & Evidence */}
              {connSubTab === 'diagnostics' && (
                <div className="space-y-4">
                  {/* Failed Tests Diagnostic Cards */}
                  <div className="space-y-3">
                    <h4 className="text-xs font-semibold font-mono text-zinc-200">
                      Root Cause Analysis & Remediation Evidence
                    </h4>
                    {displayConnTests.filter((t) => t.status === 'failed' || t.status === 'timeout').length > 0 ? (
                      displayConnTests
                        .filter((t) => t.status === 'failed' || t.status === 'timeout')
                        .map((test) => (
                          <div
                            key={test.test_id}
                            className="p-3.5 rounded-lg bg-[#14141e] border border-rose-900/40 space-y-2"
                          >
                            <div className="flex items-center justify-between text-xs font-mono">
                              <span className="font-bold text-rose-300">
                                {test.source_device_name} ➔ {test.target_device_name} ({test.target_ip})
                              </span>
                              <span className="px-2 py-0.5 rounded text-[10px] bg-rose-950 text-rose-300 border border-rose-800">
                                {test.status.toUpperCase()} ({test.packet_loss_percent}% Loss)
                              </span>
                            </div>

                            {test.diagnostic && (
                              <div className="text-xs text-zinc-300 font-mono">
                                <strong>Diagnosis:</strong> {test.diagnostic}
                              </div>
                            )}

                            {test.potential_causes && test.potential_causes.length > 0 && (
                              <div className="text-xs font-mono">
                                <span className="text-amber-400 font-semibold block mb-1">Potential Causes:</span>
                                <ul className="list-disc list-inside text-zinc-400 space-y-0.5">
                                  {test.potential_causes.map((c, idx) => (
                                    <li key={idx}>{c}</li>
                                  ))}
                                </ul>
                              </div>
                            )}

                            {test.remediation_suggestions && test.remediation_suggestions.length > 0 && (
                              <div className="text-xs font-mono">
                                <span className="text-emerald-400 font-semibold block mb-1">
                                  Suggested Remediation:
                                </span>
                                <ul className="list-disc list-inside text-zinc-400 space-y-0.5">
                                  {test.remediation_suggestions.map((s, idx) => (
                                    <li key={idx}>{s}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </div>
                        ))
                    ) : (
                      <div className="p-4 rounded-lg bg-emerald-950/20 border border-emerald-800/40 text-xs font-mono text-emerald-300 flex items-center gap-2">
                        <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                        <span>No connectivity failures detected! All network paths are healthy.</span>
                      </div>
                    )}
                  </div>

                  {/* Device Diagnostics State Table */}
                  {displayDiagnostics.length > 0 && (
                    <div className="space-y-2 pt-2">
                      <h4 className="text-xs font-semibold font-mono text-zinc-200">
                        Live Device Configuration State
                      </h4>
                      <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017] max-h-56 overflow-y-auto">
                        <table className="w-full text-left border-collapse text-xs font-mono">
                          <thead>
                            <tr className="border-b border-[#1c1c28] text-zinc-400 bg-[#12121a]">
                              <th className="py-2 px-3 font-normal">Device</th>
                              <th className="py-2 px-3 font-normal">Role</th>
                              <th className="py-2 px-3 font-normal">Configured IPs</th>
                              <th className="py-2 px-3 font-normal">Default Gateway</th>
                              <th className="py-2 px-3 font-normal">Static Routes</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#1a1a24]">
                            {displayDiagnostics.map((d) => (
                              <tr key={d.device_name} className="hover:bg-[#14141e] transition-colors">
                                <td className="py-2 px-3 text-emerald-400 font-semibold">{d.device_name}</td>
                                <td className="py-2 px-3 text-zinc-400">{d.device_role}</td>
                                <td className="py-2 px-3 text-cyan-300">{d.ip_addresses.join(', ') || '—'}</td>
                                <td className="py-2 px-3 text-emerald-300">{d.default_gateway || '—'}</td>
                                <td className="py-2 px-3 text-zinc-300">{d.static_routes.length} routes</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </>
          )}

          {/* Scope Note Banner */}
          <div className="p-3 rounded-lg bg-[#14141d] border border-[#222230] text-[11px] font-mono text-zinc-400">
            <span className="text-zinc-200 font-semibold">Scope Boundary (Tasks 08–11):</span> Authentic PTMP IPC execution against Cisco Packet Tracer 9.0.0. Device instantiation, cabling, IP addressing, static routing, and live connectivity validation (ICMP Ping / Traceroute).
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

            {activeTab === 'connectivity' && (
              <>
                {isExecutingConn && (
                  <button
                    onClick={handleCancelConnectivity}
                    disabled={isCancellingConn}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-mono text-zinc-200 transition-colors"
                  >
                    <StopCircle className="w-4 h-4 text-rose-400" />
                    <span>{isCancellingConn ? 'Cancelling...' : 'Cancel Testing'}</span>
                  </button>
                )}

                {connStatus && (connStatus.failed_count > 0 || connStatus.timeout_count > 0) && (
                  <button
                    onClick={handleRetryFailedConnectivity}
                    disabled={isExecutingConn}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-amber-900/60 hover:bg-amber-800/80 border border-amber-700/60 text-xs font-mono text-amber-200 transition-colors"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Rerun Failed Only ({connStatus.failed_count + connStatus.timeout_count})</span>
                  </button>
                )}

                <button
                  onClick={() => setShowRunConnConfirm(true)}
                  disabled={
                    !isIpcReady ||
                    isExecutingConn ||
                    displayConnTests.length === 0 ||
                    (connPreview !== null && (!connPreview.devices_ready || !connPreview.links_ready))
                  }
                  className="flex items-center gap-2 px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-800 disabled:text-zinc-600 text-xs font-mono font-bold text-white shadow-lg shadow-emerald-950/40 transition-all"
                >
                  {isExecutingConn ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Validating Network...</span>
                    </>
                  ) : (
                    <>
                      <Activity className="w-4 h-4 text-emerald-200" />
                      <span>
                        {connStatus && connStatus.status === 'completed'
                          ? 'Rerun Connectivity Tests'
                          : 'Run Connectivity Validation'}
                      </span>
                    </>
                  )}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Configuration Confirmation Modal */}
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

        {/* Connectivity Confirmation Modal */}
        {showRunConnConfirm && (
          <div className="fixed inset-0 z-60 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
            <div className="w-full max-w-md bg-[#12121a] border border-[#2c2c3c] rounded-xl p-5 space-y-4 shadow-2xl">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-emerald-950/60 border border-emerald-700/50 flex items-center justify-center text-emerald-400">
                  <Activity className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="text-sm font-semibold font-mono text-zinc-100">
                    Run Live Network Validation
                  </h4>
                  <span className="text-xs text-zinc-400">Packet Tracer IPC Execution</span>
                </div>
              </div>

              <p className="text-xs text-zinc-300 font-mono leading-relaxed">
                This will execute genuine ICMP ping and traceroute commands on live Packet Tracer devices (PCs, Routers, Servers) and stream output in real time over PTMP IPC.
              </p>

              <div className="p-3 rounded bg-[#161622] border border-[#222232] text-xs font-mono text-zinc-400 space-y-1">
                <div>* Total Tests: <strong>{displayConnTests.length}</strong></div>
                <div>* Traceroute Paths: <strong>{includeTraceroute ? 'Enabled' : 'Disabled'}</strong></div>
                <div>* Category Filter: <strong>{selectedConnCategory}</strong></div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  onClick={() => setShowRunConnConfirm(false)}
                  className="px-3.5 py-1.5 rounded-lg bg-[#1a1a24] hover:bg-[#222232] text-xs font-mono text-zinc-300 transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={handleStartConnectivity}
                  className="flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-mono font-bold text-white transition-colors"
                >
                  <Activity className="w-3.5 h-3.5" />
                  <span>Start Validation</span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Live Output Viewer Modal */}
        {selectedTestItem && (
          <div className="fixed inset-0 z-60 flex items-center justify-center bg-black/85 backdrop-blur-sm p-4">
            <div className="w-full max-w-2xl bg-[#0c0c12] border border-[#262638] rounded-xl overflow-hidden shadow-2xl flex flex-col max-h-[85vh]">
              <div className="px-5 py-3 border-b border-[#202030] bg-[#12121a] flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-emerald-400" />
                  <span className="text-xs font-mono font-bold text-zinc-200">
                    Live Output — {selectedTestItem.source_device_name} ({selectedTestItem.command})
                  </span>
                </div>
                <button
                  onClick={() => setSelectedTestItem(null)}
                  className="p-1 text-zinc-400 hover:text-zinc-200 rounded hover:bg-[#1c1c28]"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="p-4 overflow-y-auto space-y-3 font-mono text-xs">
                {/* Meta details */}
                <div className="flex items-center justify-between p-2 rounded bg-[#14141e] border border-[#222230] text-[11px]">
                  <div>
                    <span className="text-zinc-500">Target: </span>
                    <span className="text-cyan-300">{selectedTestItem.target_device_name} ({selectedTestItem.target_ip})</span>
                  </div>
                  <div>
                    <span className="text-zinc-500">Status: </span>
                    <span className={selectedTestItem.status === 'passed' ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                      {selectedTestItem.status.toUpperCase()} ({selectedTestItem.packet_loss_percent}% loss)
                    </span>
                  </div>
                  <div>
                    <span className="text-zinc-500">Elapsed: </span>
                    <span className="text-zinc-300">{selectedTestItem.duration_seconds}s</span>
                  </div>
                </div>

                {/* Traceroute hops if available */}
                {selectedTestItem.hops && selectedTestItem.hops.length > 0 && (
                  <div className="p-3 rounded bg-[#101018] border border-[#202030] space-y-2">
                    <span className="text-zinc-400 font-bold text-[11px] block">Traceroute Path Verification:</span>
                    <div className="space-y-1">
                      {selectedTestItem.hops.map((h) => (
                        <div key={h.hop_number} className="flex items-center gap-3 text-[11px] text-zinc-300">
                          <span className="w-5 text-zinc-500 font-bold">#{h.hop_number}</span>
                          <span className="text-emerald-400 font-semibold">{h.ip_address}</span>
                          <span className="text-zinc-500">{h.latency_ms !== null ? `${h.latency_ms} ms` : '* ms'}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Raw Streamed Output */}
                <div>
                  <span className="text-zinc-400 font-bold text-[11px] block mb-1">
                    Packet Tracer TerminalLine Streamed Output:
                  </span>
                  <pre className="p-3 rounded-lg bg-[#07070b] border border-[#1b1b26] text-emerald-400 overflow-x-auto whitespace-pre-wrap text-[11px] leading-relaxed">
                    {selectedTestItem.raw_output || 'No output captured for this test.'}
                  </pre>
                </div>
              </div>

              <div className="px-5 py-3 border-t border-[#202030] bg-[#12121a] flex justify-end">
                <button
                  onClick={() => setSelectedTestItem(null)}
                  className="px-4 py-1.5 rounded-lg bg-[#1c1c28] hover:bg-[#252538] text-xs font-mono text-zinc-200"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        )}

      </div>
    </div>
  );
};
