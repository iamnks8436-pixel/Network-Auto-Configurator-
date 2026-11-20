import React, { useEffect, useState } from 'react';
import {
  FolderKanban,
  UploadCloud,
  Cpu,
  Plus,
  ArrowRight,
  RefreshCw,
  Clock,
  Layers,
  ChevronRight,
  Activity,
} from 'lucide-react';
import { StatCard } from '../components/common/StatCard';
import { StatusBadge } from '../components/common/StatusBadge';
import type { DashboardSummary, Project } from '../types/project';
import { nacApi } from '../api/projects';

interface DashboardProps {
  onNavigateToNewProject: () => void;
  onNavigateToImport?: () => void;
  onSelectProject: (project: Project) => void;
}

export const Dashboard: React.FC<DashboardProps> = ({
  onNavigateToNewProject,
  onNavigateToImport,
  onSelectProject,
}) => {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSummary = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await nacApi.getDashboardSummary();
      setSummary(data);
    } catch (err) {
      console.error('Failed to load dashboard summary:', err);
      setError('Unable to connect to NAC backend. Check that the FastAPI server is running.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSummary();
  }, []);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Welcome Banner */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-6 border-b border-[#202028]">
        <div>
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            <span className="text-xs font-mono uppercase text-emerald-400 tracking-wider">Topology Engine Active</span>
          </div>
          <h2 className="text-2xl font-bold text-zinc-100 tracking-tight mt-1">
            Network Operations Center
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Universal topology intelligence for Cisco Packet Tracer, PNETLab, and physical networks.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={fetchSummary}
            disabled={loading}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#141419] hover:bg-[#1c1c24] border border-[#23232c] text-xs font-mono text-zinc-300 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh Stats
          </button>
          <button
            onClick={onNavigateToNewProject}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-semibold text-xs font-mono transition-colors shadow-sm"
          >
            <Plus className="w-4 h-4 stroke-[2.5]" />
            Create Project
          </button>
        </div>
      </div>

      {/* Error state if backend disconnected */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-950/20 border border-rose-800/40 text-xs font-mono text-rose-300 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-rose-500" />
            {error}
          </div>
          <button
            onClick={fetchSummary}
            className="underline hover:text-white"
          >
            Retry
          </button>
        </div>
      )}

      {/* Stat Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Projects"
          value={summary ? summary.total_projects : (loading ? '...' : 0)}
          subtitle="Configured network workspaces"
          icon={FolderKanban}
          accent="emerald"
        />
        <StatCard
          title="Uploaded Topologies"
          value={summary ? summary.uploaded_topologies : (loading ? '...' : 0)}
          subtitle="Screenshots, .unl & .pkt files"
          icon={UploadCloud}
          accent="cyan"
        />
        <StatCard
          title="Detected Devices"
          value={summary ? summary.detected_devices : (loading ? '...' : 0)}
          subtitle="Routers, switches, firewalls"
          icon={Cpu}
          accent="indigo"
        />
        <StatCard
          title="Engine Status"
          value="LOCAL-ONLY"
          subtitle="Phase 1: Zero cloud leaks"
          icon={Activity}
          accent="amber"
        />
      </div>

      {/* Main Grid: Recent Projects & Quick Workflow */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Recent Projects Table - 2 Columns */}
        <div className="lg:col-span-2 bg-[#101015] border border-[#202028] rounded-xl p-5 flex flex-col">
          <div className="flex items-center justify-between pb-4 border-b border-[#1c1c24]">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-emerald-400" />
              <h3 className="text-sm font-semibold text-zinc-100 font-mono tracking-wide">
                Recent Projects
              </h3>
            </div>
            <span className="text-xs font-mono text-zinc-500">
              {summary?.recent_projects.length || 0} active
            </span>
          </div>

          <div className="flex-1 mt-4">
            {loading ? (
              <div className="py-12 flex flex-col items-center justify-center text-zinc-500 gap-2">
                <RefreshCw className="w-5 h-5 animate-spin text-zinc-400" />
                <span className="text-xs font-mono">Loading projects...</span>
              </div>
            ) : summary?.recent_projects && summary.recent_projects.length > 0 ? (
              <div className="divide-y divide-[#181822]">
                {summary.recent_projects.map((proj) => (
                  <div
                    key={proj.id}
                    onClick={() => onSelectProject(proj)}
                    className="py-3 px-2 flex items-center justify-between hover:bg-[#14141b] rounded-lg transition-colors cursor-pointer group"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-zinc-200 group-hover:text-emerald-400 transition-colors font-mono">
                          {proj.name}
                        </span>
                        <StatusBadge status={proj.status} />
                        <StatusBadge status={proj.topology_type} type="type" />
                      </div>
                      <p className="text-[11px] text-zinc-500 truncate max-w-md">
                        {proj.description || 'No description provided'}
                      </p>
                    </div>

                    <div className="flex items-center gap-4 text-xs font-mono text-zinc-400">
                      <span className="text-zinc-500">
                        {proj.device_count} dev · {proj.connection_count} links
                      </span>
                      <ChevronRight className="w-4 h-4 text-zinc-600 group-hover:text-emerald-400 transition-colors" />
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="py-12 flex flex-col items-center justify-center text-center space-y-3">
                <div className="w-12 h-12 rounded-full bg-[#16161f] border border-[#252533] flex items-center justify-center text-zinc-500">
                  <Layers className="w-6 h-6" />
                </div>
                <div>
                  <p className="text-sm font-medium text-zinc-300">No projects created yet</p>
                  <p className="text-xs text-zinc-500 mt-0.5">Start by initializing your first network topology workspace</p>
                </div>
                <button
                  onClick={onNavigateToNewProject}
                  className="mt-2 flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-mono hover:bg-emerald-500/20 transition-colors"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Create First Project
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Quick Actions & Platform Support Panel - 1 Column */}
        <div className="space-y-4">
          <div className="bg-[#101015] border border-[#202028] rounded-xl p-5">
            <h3 className="text-xs font-mono font-semibold text-zinc-400 uppercase tracking-wider mb-3">
              Fast Track Workflow
            </h3>
            <div className="space-y-2.5">
              <button
                onClick={onNavigateToNewProject}
                className="w-full text-left p-3 rounded-lg bg-[#14141a] hover:bg-[#1a1a24] border border-[#20202a] transition-all group"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-zinc-200 group-hover:text-emerald-400 font-mono">
                    Blank Network Canvas
                  </span>
                  <ArrowRight className="w-3.5 h-3.5 text-zinc-500 group-hover:text-emerald-400 transition-colors" />
                </div>
                <p className="text-[11px] text-zinc-500 mt-1">
                  Design topologies manually using drag-and-drop network devices.
                </p>
              </button>

              <button
                onClick={onNavigateToImport || onNavigateToNewProject}
                className="w-full text-left p-3 rounded-lg bg-[#14141a] hover:bg-[#1a1a24] border border-[#20202a] transition-all group"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-zinc-200 group-hover:text-cyan-400 font-mono">
                    Import Topology File
                  </span>
                  <ArrowRight className="w-3.5 h-3.5 text-zinc-500 group-hover:text-cyan-400 transition-colors" />
                </div>
                <p className="text-[11px] text-zinc-500 mt-1">
                  Upload PNETLab (.unl), Cisco Packet Tracer, or diagram images.
                </p>
              </button>
            </div>
          </div>

          {/* Architecture Status */}
          <div className="bg-[#101015] border border-[#202028] rounded-xl p-5 space-y-3">
            <h3 className="text-xs font-mono font-semibold text-zinc-400 uppercase tracking-wider">
              Supported Platforms
            </h3>
            <div className="space-y-2 text-xs font-mono">
              <div className="flex items-center justify-between p-2 rounded bg-[#0b0b0e] border border-[#1a1a22]">
                <span className="text-zinc-300">Cisco Packet Tracer</span>
                <span className="text-emerald-400 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/20">
                  UNTM Model Ready
                </span>
              </div>
              <div className="flex items-center justify-between p-2 rounded bg-[#0b0b0e] border border-[#1a1a22]">
                <span className="text-zinc-300">PNETLab (.unl)</span>
                <span className="text-cyan-400 text-[10px] px-1.5 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/20">
                  UNTM Model Ready
                </span>
              </div>
              <div className="flex items-center justify-between p-2 rounded bg-[#0b0b0e] border border-[#1a1a22]">
                <span className="text-zinc-300">Topology Vision (CV)</span>
                <span className="text-purple-400 text-[10px] px-1.5 py-0.5 rounded bg-purple-500/10 border border-purple-500/20">
                  Phase 1 Prep
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
