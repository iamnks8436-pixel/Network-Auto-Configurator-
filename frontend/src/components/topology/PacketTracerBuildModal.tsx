import React, { useState, useEffect, useCallback } from 'react';
import {
  Boxes,
  Zap,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Loader2,
  RefreshCw,
  X,
  ExternalLink,
  StopCircle,
} from 'lucide-react';
import type { Project } from '../../types/project';
import type {
  PTMPDeviceBuildPreviewResponse,
  PTMPDeviceBuildStatusResponse,
  PTMPIpcStatusResponse,
} from '../../types/packet_tracer';
import {
  previewDeviceBuild,
  executeDeviceBuild,
  getDeviceBuildStatus,
  cancelDeviceBuild,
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
  const [ipcStatus, setIpcStatus] = useState<PTMPIpcStatusResponse | null>(null);
  const [preview, setPreview] = useState<PTMPDeviceBuildPreviewResponse | null>(null);
  const [buildStatus, setBuildStatus] = useState<PTMPDeviceBuildStatusResponse | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState<boolean>(false);
  const [isExecuting, setIsExecuting] = useState<boolean>(false);
  const [isCancelling, setIsCancelling] = useState<boolean>(false);
  const [autoRename, setAutoRename] = useState<boolean>(true);
  const [retryFailedOnly, setRetryFailedOnly] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Check IPC connection and load preview
  const fetchStatusAndPreview = useCallback(async () => {
    if (!project?.id) return;
    setIsLoadingPreview(true);
    setErrorMessage(null);
    try {
      // 1. Check IPC status
      const ipc = await getIpcStatus();
      setIpcStatus(ipc);

      // 2. Fetch Build Preview
      const prev = await previewDeviceBuild(project.id);
      setPreview(prev);

      // 3. Check for previous build status
      try {
        const pastStatus = await getDeviceBuildStatus(project.id);
        if (pastStatus && pastStatus.status !== 'idle') {
          setBuildStatus(pastStatus);
        }
      } catch {
        // No past status, which is normal
      }
    } catch (err: any) {
      console.error('Error fetching preview:', err);
      setErrorMessage(err.message || 'Failed to generate build preview');
    } finally {
      setIsLoadingPreview(false);
    }
  }, [project?.id]);

  useEffect(() => {
    if (isOpen && project?.id) {
      fetchStatusAndPreview();
    }
  }, [isOpen, project?.id, fetchStatusAndPreview]);

  // Handle building devices in Packet Tracer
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
    } catch (err: any) {
      console.error('Build execution failed:', err);
      setErrorMessage(err.message || 'Failed to execute device creation');
    } finally {
      setIsExecuting(false);
    }
  };

  // Handle cancel build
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

  if (!isOpen) return null;

  const isIpcReady = ipcStatus?.state === 'IPC_READY';
  const displayItems = buildStatus?.devices || preview?.devices || [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="relative w-full max-w-4xl bg-[#0e0e13] border border-[#242432] rounded-xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-[#20202d] bg-[#12121a] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-emerald-950/60 border border-emerald-700/50 flex items-center justify-center text-emerald-400">
              <Boxes className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-semibold font-mono text-zinc-100">
                  Build Devices in Cisco Packet Tracer 9.0.0
                </h3>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-950/70 border border-emerald-800/40 text-emerald-300">
                  PTMP IPC
                </span>
              </div>
              <p className="text-xs text-zinc-400 mt-0.5">
                Automatically instantiate network devices on the running Packet Tracer canvas from UNTM topology.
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
                  Cisco Packet Tracer 9.0.0 must be launched and authenticated before creating devices.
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

          {/* Error Banner */}
          {errorMessage && (
            <div className="p-3.5 rounded-lg bg-rose-950/40 border border-rose-800/50 flex items-start gap-3">
              <XCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
              <div className="flex-1">
                <h4 className="text-xs font-semibold text-rose-200">Execution Error</h4>
                <p className="text-xs text-rose-300/90 mt-0.5 font-mono">{errorMessage}</p>
              </div>
            </div>
          )}

          {/* Configuration Bar */}
          <div className="p-4 rounded-lg bg-[#12121a] border border-[#20202c] flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-6">
              {/* Auto Rename Toggle */}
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

              {/* Retry Failed Only Toggle */}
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

          {/* Build Progress Status Bar */}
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

              {/* Progress Bar */}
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

          {/* Device Mapping & Creation Table */}
          <div className="rounded-lg border border-[#20202c] overflow-hidden bg-[#101017]">
            <div className="px-4 py-2.5 bg-[#14141d] border-b border-[#20202c] flex items-center justify-between">
              <span className="text-xs font-mono font-bold text-zinc-300 uppercase">
                Device Creation Plan ({displayItems.length} Devices)
              </span>
              <span className="text-[11px] font-mono text-zinc-500">
                Target: Logical Workspace Canvas
              </span>
            </div>

            <div className="overflow-x-auto max-h-72 overflow-y-auto">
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
                  {displayItems.map((item) => (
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
                          <div className="flex items-center gap-1.5">
                            {item.pt_assigned_name && item.pt_assigned_name !== item.pt_final_name && (
                              <span className="text-zinc-500 line-through text-[11px]">
                                {item.pt_assigned_name}
                              </span>
                            )}
                            <span className="text-emerald-300 font-semibold">
                              {item.pt_final_name || item.pt_assigned_name}
                            </span>
                          </div>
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
                        ) : item.status === 'creating' ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-cyan-950/60 border border-cyan-800/40 text-cyan-300 animate-pulse">
                            <Loader2 className="w-3 h-3 animate-spin" />
                            Creating
                          </span>
                        ) : item.status === 'failed' ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-rose-950/60 border border-rose-800/40 text-rose-300">
                            <XCircle className="w-3 h-3" />
                            Failed
                          </span>
                        ) : item.status === 'skipped' ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-zinc-800 text-zinc-400">
                            Skipped
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-[#1a1a24] text-zinc-500">
                            Pending
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                  {displayItems.length === 0 && (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-zinc-500">
                        {isLoadingPreview ? 'Loading build preview...' : 'No devices found in this project.'}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Scope Note Banner */}
          <div className="p-3 rounded-lg bg-[#14141d] border border-[#222230] text-[11px] font-mono text-zinc-400">
            <span className="text-zinc-200 font-semibold">Scope Boundary (Task 08):</span> Device creation and coordinate layout only. Cables, interface links, IP addressing, and IOS CLI configurations will be implemented in subsequent tasks.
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
              disabled={!isIpcReady || isExecuting || displayItems.length === 0}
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
                      : 'Build in Packet Tracer'}
                  </span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
