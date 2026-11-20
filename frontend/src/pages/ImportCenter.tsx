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
} from 'lucide-react';
import type { Project } from '../types/project';
import type { UploadItem } from '../types/upload';
import { nacApi } from '../api/projects';
import { uploadApi } from '../api/uploads';

interface ImportCenterProps {
  currentProject: Project | null;
  onNavigateToNewProject: () => void;
}

export const ImportCenter: React.FC<ImportCenterProps> = ({
  currentProject,
  onNavigateToNewProject,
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

  // Fetch project list
  useEffect(() => {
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
            Ingest network topologies from images, PNETLab projects, or Packet Tracer files.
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
                  {p.name}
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

      {/* Scope Limitation Info Banner */}
      <div className="p-3.5 rounded-xl bg-[#111116] border border-[#22222b] flex items-start gap-3 text-xs">
        <Info className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5 text-zinc-400">
          <p className="font-semibold text-zinc-200 font-mono text-[11px]">
            Task 02 Scope: Storage & Metadata Recording
          </p>
          <p className="text-[11px] leading-relaxed">
            Uploaded network topology files are validated for size and magic headers, sanitized against directory traversal, and safely stored under <code className="text-emerald-400 font-mono">storage/uploads/</code>. Automated parsing of .unl XML and image OCR recognition belong to subsequent milestones.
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
            <span className="px-2 py-0.5 rounded bg-purple-950/40 border border-purple-800/40 text-[10px] font-mono text-purple-300">
              .PNG
            </span>
            <span className="px-2 py-0.5 rounded bg-purple-950/40 border border-purple-800/40 text-[10px] font-mono text-purple-300">
              .JPG / .JPEG
            </span>
            <span className="px-2 py-0.5 rounded bg-cyan-950/40 border border-cyan-800/40 text-[10px] font-mono text-cyan-300">
              .UNL (PNETLab)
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
                uploads.map((item) => (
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
                      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-950/40 border border-emerald-800/40 text-[10px] text-emerald-400">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                        {item.status}
                      </span>
                    </td>

                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleDeleteUpload(item.id)}
                        title="Delete upload and remove local file"
                        className="p-1.5 rounded hover:bg-rose-950/40 text-zinc-500 hover:text-rose-400 transition-colors"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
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
    </div>
  );
};

