import React, { useState } from 'react';
import {
  FolderPlus,
  FileImage,
  FileCode,
  Network,
  Sparkles,
  ArrowRight,
  AlertCircle,
  Upload,
  CheckCircle2,
  X,
} from 'lucide-react';
import type { TopologyType, Project } from '../types/project';
import { nacApi } from '../api/projects';
import { uploadApi } from '../api/uploads';

interface NewProjectProps {
  onProjectCreated: (project: Project) => void;
  onCancel: () => void;
}

export const NewProject: React.FC<NewProjectProps> = ({
  onProjectCreated,
  onCancel,
}) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [topologyType, setTopologyType] = useState<TopologyType>('manual');
  const [selectedPreset, setSelectedPreset] = useState<'blank' | 'p2p' | 'campus'>('blank');
  
  // File upload state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
  };

  const validateFile = (file: File): boolean => {
    const validExtensions = ['png', 'jpg', 'jpeg', 'unl', 'pkt'];
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!ext || !validExtensions.includes(ext)) {
      setError(`Unsupported file type '.${ext}'. Allowed: .png, .jpg, .jpeg, .unl, .pkt`);
      return false;
    }
    if (file.size === 0) {
      setError('File is empty (0 bytes). Please select a valid file.');
      return false;
    }
    if (file.size > 20 * 1024 * 1024) {
      setError('File exceeds maximum upload limit of 20 MB.');
      return false;
    }
    setError(null);
    return true;
  };

  const handleFileSelect = (file: File) => {
    if (validateFile(file)) {
      setSelectedFile(file);
    }
  };

  const getPresetTopology = () => {
    if (selectedPreset === 'p2p') {
      return {
        version: '1.0.0',
        name,
        devices: [
          {
            id: 'R1',
            name: 'HQ-Router',
            device_type: 'router',
            model: 'Cisco 2911',
            position: { x: 180, y: 180 },
            interfaces: [{ id: 'Gi0/0', name: 'GigabitEthernet0/0', ip_address: '10.0.0.1/30', enabled: true }],
          },
          {
            id: 'R2',
            name: 'Branch-Router',
            device_type: 'router',
            model: 'Cisco 2911',
            position: { x: 500, y: 180 },
            interfaces: [{ id: 'Gi0/0', name: 'GigabitEthernet0/0', ip_address: '10.0.0.2/30', enabled: true }],
          },
        ],
        connections: [
          {
            id: 'c1',
            source_device_id: 'R1',
            source_interface: 'Gi0/0',
            target_device_id: 'R2',
            target_interface: 'Gi0/0',
            link_type: 'gigabit_ethernet',
            subnet: '10.0.0.0/30',
          },
        ],
      };
    }
    if (selectedPreset === 'campus') {
      return {
        version: '1.0.0',
        name,
        devices: [
          {
            id: 'R1',
            name: 'Core-R1',
            device_type: 'router',
            position: { x: 350, y: 80 },
            interfaces: [{ id: 'Gi0/0', name: 'GigabitEthernet0/0', ip_address: '192.168.10.1/24', enabled: true }],
          },
          {
            id: 'SW1',
            name: 'Dist-SW1',
            device_type: 'switch',
            position: { x: 200, y: 220 },
            interfaces: [{ id: 'Fa0/1', name: 'FastEthernet0/1', enabled: true }],
          },
          {
            id: 'SW2',
            name: 'Dist-SW2',
            device_type: 'switch',
            position: { x: 500, y: 220 },
            interfaces: [{ id: 'Fa0/1', name: 'FastEthernet0/1', enabled: true }],
          },
        ],
        connections: [
          { id: 'c1', source_device_id: 'R1', source_interface: 'Gi0/0', target_device_id: 'SW1', target_interface: 'Fa0/1', link_type: 'ethernet' },
          { id: 'c2', source_device_id: 'R1', source_interface: 'Gi0/1', target_device_id: 'SW2', target_interface: 'Fa0/1', link_type: 'ethernet' },
        ],
      };
    }
    return undefined;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Please provide a project name.');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const topologyData = getPresetTopology();
      const project = await nacApi.createProject({
        name: name.trim(),
        description: description.trim() || undefined,
        topology_type: topologyType,
        topology_data: topologyData,
      });

      // If a file was attached, upload and persist it locally linked to this project
      if (selectedFile) {
        setUploadProgress(10);
        await uploadApi.uploadFile(project.id, selectedFile, (pct) => {
          setUploadProgress(pct);
        });
      }

      onProjectCreated(project);
    } catch (err) {
      console.error('Failed to create project:', err);
      setError(err instanceof Error ? err.message : 'Failed to create project');
    } finally {
      setLoading(false);
      setUploadProgress(null);
    }
  };

  return (
    <div className="p-8 max-w-4xl mx-auto space-y-6">
      {/* Title */}
      <div className="pb-4 border-b border-[#202028]">
        <div className="flex items-center gap-2 text-emerald-400 font-mono text-xs uppercase tracking-wider">
          <FolderPlus className="w-4 h-4" />
          <span>Project Workspace Setup</span>
        </div>
        <h2 className="text-xl font-bold text-zinc-100 mt-1">Create New Network Project</h2>
        <p className="text-xs text-zinc-400 mt-0.5">
          Define your project scope and select a topology initialization method.
        </p>
      </div>

      {error && (
        <div className="p-3.5 rounded-lg bg-rose-950/30 border border-rose-800/50 flex items-center gap-2 text-xs font-mono text-rose-300">
          <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Project Metadata */}
        <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
          <h3 className="text-xs font-mono text-zinc-400 uppercase tracking-wider">Project Details</h3>
          
          <div>
            <label className="block text-xs font-mono text-zinc-300 mb-1.5">
              Project Name <span className="text-emerald-400">*</span>
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Enterprise-HQ-Backbone or Lab-Topology-01"
              className="w-full bg-[#0a0a0d] border border-[#23232c] focus:border-emerald-500/50 focus:ring-1 focus:ring-emerald-500/20 rounded-lg px-3.5 py-2.5 text-xs font-mono text-zinc-100 placeholder:text-zinc-600 outline-none transition-all"
            />
          </div>

          <div>
            <label className="block text-xs font-mono text-zinc-300 mb-1.5">
              Description (Optional)
            </label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Provide context, routing protocols, VLAN requirements, or interface guidelines..."
              className="w-full bg-[#0a0a0d] border border-[#23232c] focus:border-emerald-500/50 focus:ring-1 focus:ring-emerald-500/20 rounded-lg px-3.5 py-2.5 text-xs text-zinc-100 placeholder:text-zinc-600 outline-none transition-all resize-none"
            />
          </div>
        </div>

        {/* Topology Source Selection */}
        <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-4">
          <h3 className="text-xs font-mono text-zinc-400 uppercase tracking-wider">
            Topology Input Method
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {/* Manual Canvas */}
            <div
              onClick={() => {
                setTopologyType('manual');
                setSelectedFile(null);
              }}
              className={`p-4 rounded-lg border cursor-pointer transition-all ${
                topologyType === 'manual'
                  ? 'bg-emerald-950/20 border-emerald-500/60 ring-1 ring-emerald-500/30'
                  : 'bg-[#0e0e13] border-[#22222a] hover:border-[#30303c]'
              }`}
            >
              <Network className={`w-5 h-5 mb-2 ${topologyType === 'manual' ? 'text-emerald-400' : 'text-zinc-400'}`} />
              <p className="text-xs font-mono font-semibold text-zinc-100">Manual Canvas</p>
              <p className="text-[11px] text-zinc-500 mt-1">Design topology interactively in the workspace</p>
            </div>

            {/* Screenshot Upload */}
            <div
              onClick={() => setTopologyType('screenshot')}
              className={`p-4 rounded-lg border cursor-pointer transition-all ${
                topologyType === 'screenshot'
                  ? 'bg-purple-950/20 border-purple-500/60 ring-1 ring-purple-500/30'
                  : 'bg-[#0e0e13] border-[#22222a] hover:border-[#30303c]'
              }`}
            >
              <FileImage className={`w-5 h-5 mb-2 ${topologyType === 'screenshot' ? 'text-purple-400' : 'text-zinc-400'}`} />
              <p className="text-xs font-mono font-semibold text-zinc-100">Screenshot Vision</p>
              <p className="text-[11px] text-zinc-500 mt-1">Upload PNG/JPG diagram (Phase 1 prepared)</p>
            </div>

            {/* PNETLab .unl */}
            <div
              onClick={() => setTopologyType('pnetlab')}
              className={`p-4 rounded-lg border cursor-pointer transition-all ${
                topologyType === 'pnetlab'
                  ? 'bg-cyan-950/20 border-cyan-500/60 ring-1 ring-cyan-500/30'
                  : 'bg-[#0e0e13] border-[#22222a] hover:border-[#30303c]'
              }`}
            >
              <FileCode className={`w-5 h-5 mb-2 ${topologyType === 'pnetlab' ? 'text-cyan-400' : 'text-zinc-400'}`} />
              <p className="text-xs font-mono font-semibold text-zinc-100">PNETLab (.unl)</p>
              <p className="text-[11px] text-zinc-500 mt-1">Import XML project topology definitions</p>
            </div>

            {/* Packet Tracer */}
            <div
              onClick={() => setTopologyType('packet_tracer')}
              className={`p-4 rounded-lg border cursor-pointer transition-all ${
                topologyType === 'packet_tracer'
                  ? 'bg-blue-950/20 border-blue-500/60 ring-1 ring-blue-500/30'
                  : 'bg-[#0e0e13] border-[#22222a] hover:border-[#30303c]'
              }`}
            >
              <Sparkles className={`w-5 h-5 mb-2 ${topologyType === 'packet_tracer' ? 'text-blue-400' : 'text-zinc-400'}`} />
              <p className="text-xs font-mono font-semibold text-zinc-100">Packet Tracer</p>
              <p className="text-[11px] text-zinc-500 mt-1">Cisco lab and simulated topology imports</p>
            </div>
          </div>

          {/* Functional File Drag and Drop Zone for Import Types */}
          {topologyType !== 'manual' && (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setIsDragging(false);
              }}
              onDrop={(e) => {
                e.preventDefault();
                setIsDragging(false);
                if (e.dataTransfer.files?.[0]) {
                  handleFileSelect(e.dataTransfer.files[0]);
                }
              }}
              className={`p-6 border-2 border-dashed rounded-xl transition-all text-center space-y-3 ${
                isDragging
                  ? 'border-emerald-500 bg-emerald-950/20'
                  : selectedFile
                  ? 'border-emerald-500/50 bg-[#0e1411]'
                  : 'border-[#262633] bg-[#09090c] hover:border-[#343444]'
              }`}
            >
              <Upload className={`w-7 h-7 mx-auto ${selectedFile ? 'text-emerald-400' : 'text-zinc-500'}`} />

              {selectedFile ? (
                <div className="space-y-1">
                  <div className="flex items-center justify-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    <span className="text-xs font-mono font-bold text-zinc-200">{selectedFile.name}</span>
                    <button
                      type="button"
                      onClick={() => setSelectedFile(null)}
                      className="p-1 text-zinc-500 hover:text-zinc-200"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <p className="text-[11px] font-mono text-zinc-400">
                    Size: {formatFileSize(selectedFile.size)} · Ready to associate with project
                  </p>
                </div>
              ) : (
                <>
                  <p className="text-xs font-mono text-zinc-300 font-semibold">
                    Drag and drop your network topology file here
                  </p>
                  <p className="text-[11px] text-zinc-500">
                    Supports <span className="font-mono text-zinc-400">.png, .jpg, .jpeg, .unl, .pkt</span> (Max 20 MB)
                  </p>
                </>
              )}

              <div>
                <label className="inline-block px-3.5 py-1.5 rounded-lg bg-[#181820] hover:bg-[#20202c] border border-[#262634] text-xs font-mono text-zinc-300 cursor-pointer transition-colors">
                  {selectedFile ? 'Change File' : 'Browse File'}
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg,.unl,.pkt"
                    className="hidden"
                    onChange={(e) => {
                      if (e.target.files?.[0]) {
                        handleFileSelect(e.target.files[0]);
                      }
                    }}
                  />
                </label>
              </div>

              {uploadProgress !== null && (
                <div className="max-w-xs mx-auto pt-2 space-y-1">
                  <div className="flex justify-between text-[10px] font-mono text-zinc-400">
                    <span>Uploading file...</span>
                    <span>{uploadProgress}%</span>
                  </div>
                  <div className="w-full bg-[#1b1b24] h-1.5 rounded-full overflow-hidden">
                    <div
                      className="bg-emerald-500 h-1.5 rounded-full transition-all"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Preset templates for manual canvas */}
          {topologyType === 'manual' && (
            <div className="pt-2">
              <p className="text-[11px] font-mono text-zinc-400 uppercase tracking-wider mb-2">
                Canvas Template
              </p>
              <div className="grid grid-cols-3 gap-3">
                <button
                  type="button"
                  onClick={() => setSelectedPreset('blank')}
                  className={`p-3 rounded-lg border text-left font-mono text-xs transition-colors ${
                    selectedPreset === 'blank'
                      ? 'border-emerald-500/50 bg-emerald-950/20 text-emerald-400'
                      : 'border-[#202028] bg-[#0c0c10] text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  <p className="font-semibold text-zinc-200">Empty Workspace</p>
                  <p className="text-[10px] text-zinc-500 mt-0.5">Start with clean canvas</p>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedPreset('p2p')}
                  className={`p-3 rounded-lg border text-left font-mono text-xs transition-colors ${
                    selectedPreset === 'p2p'
                      ? 'border-emerald-500/50 bg-emerald-950/20 text-emerald-400'
                      : 'border-[#202028] bg-[#0c0c10] text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  <p className="font-semibold text-zinc-200">Point-to-Point Link</p>
                  <p className="text-[10px] text-zinc-500 mt-0.5">2 Routers + /30 Subnet</p>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedPreset('campus')}
                  className={`p-3 rounded-lg border text-left font-mono text-xs transition-colors ${
                    selectedPreset === 'campus'
                      ? 'border-emerald-500/50 bg-emerald-950/20 text-emerald-400'
                      : 'border-[#202028] bg-[#0c0c10] text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  <p className="font-semibold text-zinc-200">Campus Access Tier</p>
                  <p className="text-[10px] text-zinc-500 mt-0.5">Core Router + 2 Distribution</p>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Buttons */}
        <div className="flex items-center justify-end gap-3 pt-4">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 rounded-lg bg-[#141419] hover:bg-[#1b1b22] border border-[#23232c] text-xs font-mono text-zinc-400 transition-colors"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={loading}
            className="flex items-center gap-2 px-5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-bold text-xs font-mono transition-colors shadow-sm"
          >
            {loading ? (
              <span>Initializing & Uploading...</span>
            ) : (
              <>
                <span>Create & Open Workspace</span>
                <ArrowRight className="w-4 h-4 stroke-[2.5]" />
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};
