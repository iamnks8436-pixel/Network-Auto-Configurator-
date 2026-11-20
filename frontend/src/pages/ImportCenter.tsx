import React, { useState, useEffect, useRef } from 'react';
import {
  UploadCloud,
  FileCode,
  FileImage,
  Sparkles,
  Trash2,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  FolderKanban,
  FileText,
  HardDrive,
  Info,
  Network,
  ArrowRight,
  ShieldCheck,
  ShieldAlert,
  X,
  AlertTriangle,
} from 'lucide-react';
import type { Project } from '../types/project';
import type { UploadItem } from '../types/upload';
import type { ImportTopologyResponse } from '../types/import';
import { nacApi } from '../api/projects';
import { uploadApi } from '../api/uploads';
import { importApi } from '../api/imports';

interface ImportCenterProps {
  currentProject: Project | null;
  onNavigateToNewProject: () => void;
  onOpenWorkspace?: (project: Project) => void;
}

export const ImportCenter: React.FC<ImportCenterProps> = ({
  currentProject,
  onNavigateToNewProject,
  onOpenWorkspace,
}) => {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>(currentProject?.id || '');
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [loadingUploads, setLoadingUploads] = useState(false);

  // Upload state
  const [isDragging, setIsDragging] = useState(false);
  const [uploadingFile, setUploadingFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Import state
  const [importingId, setImportingId] = useState<string | null>(null);
  const [importResult, setImportResult] = useState<ImportTopologyResponse | null>(null);
  const [showResultModal, setShowResultModal] = useState(false);

  // Fetch project list
  const fetchProjects = async () => {
    try {
      const list = await nacApi.getProjects();
      setProjects(list);
      if (!selectedProjectId && list.length > 0) {
        setSelectedProjectId(list[0].id);
      }
    } catch (err) {
      console.error('Failed to load projects:', err);
    }
  };

  useEffect(() => {
    fetchProjects();
  }, [selectedProjectId]);

  // Fetch uploads for selected project
  const fetchUploads = async (projId: string) => {
    if (!projId) return;
    setLoadingUploads(true);
    try {
      const data = await uploadApi.getProjectUploads(projId);
      setUploads(data);
    } catch (err) {
      console.error('Failed to load project uploads:', err);
    } finally {
      setLoadingUploads(false);
    }
  };

  useEffect(() => {
    if (selectedProjectId) {
      fetchUploads(selectedProjectId);
    } else {
      setUploads([]);
    }
  }, [selectedProjectId]);

  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
  };

  const getFileIcon = (ext: string) => {
    switch (ext.toLowerCase()) {
      case 'png':
      case 'jpg':
      case 'jpeg':
        return <FileImage className="w-4 h-4 text-purple-400" />;
      case 'unl':
        return <FileCode className="w-4 h-4 text-cyan-400" />;
      case 'pkt':
        return <Sparkles className="w-4 h-4 text-blue-400" />;
      default:
        return <FileText className="w-4 h-4 text-zinc-400" />;
    }
  };

  const handleFileUpload = async (file: File) => {
    if (!selectedProjectId) {
      setUploadError('Please select or create a project before uploading.');
      return;
    }

    setUploadError(null);
    setUploadSuccess(null);
    setUploadingFile(file);
    setUploadProgress(0);

    try {
      const item = await uploadApi.uploadFile(selectedProjectId, file, (progress) => {
        setUploadProgress(progress);
      });

      setUploadSuccess(`Successfully uploaded and stored "${item.original_filename}"`);
      setUploads((prev) => [item, ...prev]);
      setUploadingFile(null);
      setUploadProgress(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed');
      setUploadingFile(null);
      setUploadProgress(null);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  };

  const handleDeleteUpload = async (uploadId: string) => {
    try {
      await uploadApi.deleteUpload(uploadId);
      setUploads((prev) => prev.filter((u) => u.id !== uploadId));
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Failed to delete upload');
    }
  };

  const handleImportTopology = async (uploadId: string) => {
    if (!selectedProjectId) return;
    setImportingId(uploadId);
    setUploadError(null);

    try {
      const res = await importApi.importUploadTopology(selectedProjectId, uploadId, true);
      setImportResult(res);
      setShowResultModal(true);
      // Refresh uploads and projects so updated status and counts show up
      await fetchUploads(selectedProjectId);
      await fetchProjects();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Failed to import PNETLab topology');
    } finally {
      setImportingId(null);
    }
  };

  const handleNavigateToCanvas = async () => {
    if (!selectedProjectId || !onOpenWorkspace) return;
    try {
      const updatedProject = await nacApi.getProject(selectedProjectId);
      setShowResultModal(false);
      onOpenWorkspace(updatedProject);
    } catch (err) {
      console.error('Failed to switch to workspace:', err);
    }
  };

  const getStatusBadge = (status: string, ext: string) => {
    const isUnl = ext.toLowerCase() === 'unl';

    if (status === 'imported') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-950/40 border border-emerald-800/40 text-[10px] text-emerald-400 font-semibold">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
          Imported (Active)
        </span>
      );
    }
    if (status === 'imported_with_warnings') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-amber-950/40 border border-amber-800/40 text-[10px] text-amber-400 font-semibold">
          <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
          Imported (Warnings)
        </span>
      );
    }
    if (isUnl) {
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-cyan-950/40 border border-cyan-800/40 text-[10px] text-cyan-300">
          <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
          Ready to Import
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-zinc-800/40 border border-zinc-700/40 text-[10px] text-zinc-400">
        <span className="w-1.5 h-1.5 rounded-full bg-zinc-500" />
        Stored
      </span>
    );
  };

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#202028]">
        <div>
          <div className="flex items-center gap-2 text-emerald-400 font-mono text-xs uppercase tracking-wider">
            <UploadCloud className="w-4 h-4" />
            <span>Topology File Import Engine</span>
          </div>
          <h2 className="text-xl font-bold text-zinc-100 mt-1">Import Center</h2>
          <p className="text-xs text-zinc-400 mt-0.5">
            Ingest network topologies from PNETLab (.unl) files, images, or Packet Tracer files.
          </p>
        </div>

        {/* Project Selector */}
        <div className="flex items-center gap-2">
          <FolderKanban className="w-4 h-4 text-zinc-500" />
          <span className="text-xs font-mono text-zinc-400">Target Project:</span>
          {projects.length > 0 ? (
            <select
              value={selectedProjectId}
              onChange={(e) => setSelectedProjectId(e.target.value)}
              className="bg-[#121218] border border-[#23232c] text-xs font-mono text-zinc-200 rounded-lg px-3 py-1.5 outline-none focus:border-emerald-500/50"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.device_count} devs)
                </option>
              ))}
            </select>
          ) : (
            <button
              onClick={onNavigateToNewProject}
              className="text-xs font-mono text-emerald-400 underline hover:text-emerald-300"
            >
              Create a Project First
            </button>
          )}
        </div>
      </div>

      {/* Active Milestone Notice Banner */}
      <div className="p-4 rounded-xl bg-[#111116] border border-[#22222b] flex items-start gap-3.5 text-xs">
        <Info className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
        <div className="space-y-1 text-zinc-400">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded bg-cyan-950/50 border border-cyan-800/50 text-[10px] font-mono text-cyan-300 font-bold uppercase">
              Task 04 Active
            </span>
            <span className="font-semibold text-zinc-200 font-mono text-[11px]">
              PNETLab (.unl) XML Topology Parser & UNTM v1.1.0 Ingestion
            </span>
          </div>
          <p className="text-[11px] leading-relaxed">
            Uploaded PNETLab <code className="text-cyan-400 font-mono">.unl</code> XML files can now be parsed into standardized UNTM topologies. The parser extracts nodes, interfaces, and coordinates, validates network graphs with NetworkX, and maps links into the interactive workspace. Image recognition and Packet Tracer (.pkt) parsing remain scheduled for subsequent milestones.
          </p>
        </div>
      </div>

      {/* Drag & Drop Upload Zone */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`relative border-2 border-dashed rounded-xl p-8 text-center transition-all ${
          isDragging
            ? 'border-emerald-500 bg-emerald-950/20'
            : 'border-[#262633] bg-[#0c0c10] hover:border-[#38384a]'
        }`}
      >
        <div className="max-w-md mx-auto space-y-4">
          <div className="w-12 h-12 rounded-full bg-[#16161f] border border-[#242432] flex items-center justify-center mx-auto text-emerald-400">
            <UploadCloud className="w-6 h-6" />
          </div>

          <div>
            <p className="text-sm font-semibold text-zinc-200 font-mono">
              Drag & drop network topology files here
            </p>
            <p className="text-xs text-zinc-500 mt-1">
              or click below to browse from your workstation (up to 20 MB)
            </p>
          </div>

          {/* Accepted Format Pills */}
          <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
            <span className="px-2 py-0.5 rounded bg-cyan-950/40 border border-cyan-800/40 text-[10px] font-mono text-cyan-300 font-semibold">
              .UNL (PNETLab XML - Parse Ready)
            </span>
            <span className="px-2 py-0.5 rounded bg-purple-950/40 border border-purple-800/40 text-[10px] font-mono text-purple-300">
              .PNG / .JPG (Screenshots)
            </span>
            <span className="px-2 py-0.5 rounded bg-blue-950/40 border border-blue-800/40 text-[10px] font-mono text-blue-300">
              .PKT (Packet Tracer)
            </span>
          </div>

          <div>
            <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-semibold text-xs font-mono cursor-pointer transition-colors shadow-sm">
              <span>Browse Local Files</span>
              <input
                ref={fileInputRef}
                type="file"
                accept=".png,.jpg,.jpeg,.unl,.pkt"
                className="hidden"
                disabled={!selectedProjectId || uploadProgress !== null}
                onChange={(e) => {
                  if (e.target.files?.[0]) {
                    handleFileUpload(e.target.files[0]);
                  }
                }}
              />
            </label>
          </div>
        </div>

        {/* Real-time Progress Bar */}
        {uploadProgress !== null && uploadingFile && (
          <div className="mt-6 max-w-md mx-auto p-4 rounded-lg bg-[#14141a] border border-[#23232c] space-y-2">
            <div className="flex items-center justify-between text-xs font-mono">
              <span className="text-zinc-300 truncate max-w-[200px]">{uploadingFile.name}</span>
              <span className="text-emerald-400 font-bold">{uploadProgress}%</span>
            </div>
            <div className="w-full bg-[#20202a] rounded-full h-1.5 overflow-hidden">
              <div
                className="bg-emerald-500 h-1.5 rounded-full transition-all duration-150"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
            <p className="text-[10px] text-zinc-500 font-mono text-left">
              Uploading {formatFileSize(uploadingFile.size)}...
            </p>
          </div>
        )}
      </div>

      {/* Alert Messages */}
      {uploadError && (
        <div className="p-3.5 rounded-lg bg-rose-950/30 border border-rose-800/50 flex items-center justify-between text-xs font-mono text-rose-300">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
            <span>{uploadError}</span>
          </div>
          <button
            onClick={() => setUploadError(null)}
            className="text-zinc-500 hover:text-zinc-200"
          >
            ✕
          </button>
        </div>
      )}

      {uploadSuccess && (
        <div className="p-3.5 rounded-lg bg-emerald-950/30 border border-emerald-800/50 flex items-center justify-between text-xs font-mono text-emerald-300">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>{uploadSuccess}</span>
          </div>
          <button
            onClick={() => setUploadSuccess(null)}
            className="text-zinc-500 hover:text-zinc-200"
          >
            ✕
          </button>
        </div>
      )}

      {/* Uploaded Files Table */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl overflow-hidden shadow-sm">
        <div className="p-4 border-b border-[#202028] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-emerald-400" />
            <h3 className="text-xs font-mono font-semibold text-zinc-200 uppercase tracking-wider">
              Project Upload Records ({uploads.length})
            </h3>
          </div>

          <button
            onClick={() => selectedProjectId && fetchUploads(selectedProjectId)}
            disabled={loadingUploads || !selectedProjectId}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#16161f] hover:bg-[#20202c] border border-[#242432] text-xs font-mono text-zinc-400 hover:text-zinc-200 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingUploads ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-[#0b0b0e] border-b border-[#202028] text-zinc-400 uppercase text-[10px]">
              <tr>
                <th className="py-3 px-4">Original File</th>
                <th className="py-3 px-4">Format</th>
                <th className="py-3 px-4">Size</th>
                <th className="py-3 px-4">Uploaded At</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#181822]">
              {loadingUploads ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-zinc-500">
                    <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2 text-zinc-400" />
                    Loading file records...
                  </td>
                </tr>
              ) : uploads.length > 0 ? (
                uploads.map((item) => {
                  const isUnl = item.file_extension.toLowerCase() === 'unl';
                  const isBusy = importingId === item.id;

                  return (
                    <tr key={item.id} className="hover:bg-[#14141b] transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2.5">
                          <div className="p-1.5 rounded bg-[#181820] border border-[#23232c]">
                            {getFileIcon(item.file_extension)}
                          </div>
                          <div>
                            <p className="font-semibold text-zinc-200">{item.original_filename}</p>
                            <p className="text-[10px] text-zinc-500">ID: {item.id.slice(0, 8)}...</p>
                          </div>
                        </div>
                      </td>

                      <td className="py-3 px-4">
                        <span className="uppercase px-2 py-0.5 rounded bg-[#181820] border border-[#252533] text-[10px] text-zinc-300">
                          .{item.file_extension}
                        </span>
                      </td>

                      <td className="py-3 px-4 text-zinc-400">{formatFileSize(item.file_size)}</td>

                      <td className="py-3 px-4 text-zinc-400">
                        {new Date(item.created_at).toLocaleString()}
                      </td>

                      <td className="py-3 px-4">
                        {getStatusBadge(item.status, item.file_extension)}
                      </td>

                      <td className="py-3 px-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          {isUnl && (
                            <button
                              onClick={() => handleImportTopology(item.id)}
                              disabled={isBusy}
                              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-md bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 text-[11px] font-semibold transition-colors disabled:opacity-50"
                            >
                              {isBusy ? (
                                <>
                                  <RefreshCw className="w-3 h-3 animate-spin" />
                                  <span>Importing...</span>
                                </>
                              ) : (
                                <>
                                  <Network className="w-3 h-3" />
                                  <span>{item.status === 'imported' ? 'Re-import' : 'Import Topology'}</span>
                                </>
                              )}
                            </button>
                          )}

                          <button
                            onClick={() => handleDeleteUpload(item.id)}
                            title="Delete upload and remove local file"
                            className="p-1.5 rounded hover:bg-rose-950/40 text-zinc-500 hover:text-rose-400 transition-colors"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-zinc-500">
                    {selectedProjectId
                      ? 'No files uploaded to this project yet.'
                      : 'Please select a project to view uploaded files.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Import Result Summary Modal */}
      {showResultModal && importResult && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="bg-[#101016] border border-[#242432] rounded-2xl max-w-xl w-full p-6 shadow-2xl space-y-6">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-3">
                <div className={`p-2.5 rounded-xl border ${
                  importResult.validation_result.is_valid
                    ? 'bg-emerald-950/40 border-emerald-800/40 text-emerald-400'
                    : 'bg-amber-950/40 border-amber-800/40 text-amber-400'
                }`}>
                  {importResult.validation_result.is_valid ? (
                    <ShieldCheck className="w-6 h-6" />
                  ) : (
                    <ShieldAlert className="w-6 h-6" />
                  )}
                </div>
                <div>
                  <h3 className="text-base font-bold text-zinc-100 font-mono">
                    PNETLab Topology Imported
                  </h3>
                  <p className="text-xs text-zinc-400 mt-0.5">
                    Parsed from XML and validated with Universal Network Topology Model
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowResultModal(false)}
                className="p-1 rounded-lg text-zinc-500 hover:text-zinc-200 hover:bg-[#1a1a24] transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Topology Statistics Counters */}
            <div className="grid grid-cols-3 gap-3">
              <div className="p-3 rounded-xl bg-[#14141c] border border-[#20202c]">
                <p className="text-[10px] font-mono text-zinc-500 uppercase">Devices Extracted</p>
                <p className="text-xl font-bold font-mono text-emerald-400 mt-0.5">
                  {importResult.device_count}
                </p>
              </div>

              <div className="p-3 rounded-xl bg-[#14141c] border border-[#20202c]">
                <p className="text-[10px] font-mono text-zinc-500 uppercase">Links Reconstructed</p>
                <p className="text-xl font-bold font-mono text-cyan-400 mt-0.5">
                  {importResult.connection_count}
                </p>
              </div>

              <div className="p-3 rounded-xl bg-[#14141c] border border-[#20202c]">
                <p className="text-[10px] font-mono text-zinc-500 uppercase">Validation</p>
                <p className={`text-xs font-bold font-mono mt-2 ${
                  importResult.validation_result.is_valid ? 'text-emerald-400' : 'text-amber-400'
                }`}>
                  {importResult.validation_result.is_valid ? '100% Valid' : `${importResult.validation_result.total_warnings} Warnings`}
                </p>
              </div>
            </div>

            {/* Warnings or Unsupported features if present */}
            {importResult.warnings.length > 0 && (
              <div className="p-3.5 rounded-xl bg-amber-950/20 border border-amber-800/30 space-y-2 max-h-36 overflow-y-auto">
                <div className="flex items-center gap-2 text-xs font-mono font-bold text-amber-400">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Parser Warnings ({importResult.warnings.length})</span>
                </div>
                <ul className="space-y-1 text-[11px] text-zinc-400 font-mono list-disc list-inside">
                  {importResult.warnings.map((w, idx) => (
                    <li key={idx} className="truncate">{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Actions */}
            <div className="flex items-center justify-end gap-3 pt-2 border-t border-[#202028]">
              <button
                onClick={() => setShowResultModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-mono text-zinc-400 hover:text-zinc-200 hover:bg-[#161622] transition-colors"
              >
                Close
              </button>

              {onOpenWorkspace && (
                <button
                  onClick={handleNavigateToCanvas}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-bold text-xs font-mono transition-colors shadow-sm"
                >
                  <span>Open in Workspace</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
