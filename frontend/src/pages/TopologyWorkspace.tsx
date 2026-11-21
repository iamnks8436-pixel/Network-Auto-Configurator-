import React, { useEffect, useState } from 'react';
import { Network, Plus } from 'lucide-react';
import { TopologyCanvas } from '../components/topology/TopologyCanvas';
import type { Project } from '../types/project';
import { StatusBadge } from '../components/common/StatusBadge';
import { nacApi } from '../api/projects';

interface TopologyWorkspaceProps {
  currentProject: Project | null;
  onProjectUpdated: (project: Project) => void;
  onNavigateToNewProject: () => void;
  onNavigateToSettings?: () => void;
}

export const TopologyWorkspace: React.FC<TopologyWorkspaceProps> = ({
  currentProject,
  onProjectUpdated,
  onNavigateToNewProject,
  onNavigateToSettings,
}) => {
  const [allProjects, setAllProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>(currentProject?.id || '');
  const [activeProject, setActiveProject] = useState<Project | null>(currentProject);

  useEffect(() => {
    const loadProjects = async () => {
      try {
        const list = await nacApi.getProjects();
        setAllProjects(list);
        if (!activeProject && list.length > 0) {
          setActiveProject(list[0]);
          setSelectedProjectId(list[0].id);
        }
      } catch (err) {
        console.error('Failed to load project list:', err);
      }
    };
    loadProjects();
  }, []);

  useEffect(() => {
    if (currentProject) {
      setActiveProject(currentProject);
      setSelectedProjectId(currentProject.id);
    }
  }, [currentProject]);

  const handleProjectSelect = async (id: string) => {
    setSelectedProjectId(id);
    const found = allProjects.find((p) => p.id === id);
    if (found) {
      try {
        const fullProject = await nacApi.getProject(id);
        setActiveProject(fullProject);
        onProjectUpdated(fullProject);
      } catch {
        setActiveProject(found);
      }
    }
  };

  return (
    <div className="flex flex-col h-full bg-[#08080a] overflow-hidden">
      {/* Workspace Header / Project Switcher */}
      <div className="h-12 bg-[#0c0c10] border-b border-[#202028] px-6 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Network className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-mono font-bold text-zinc-200">Topology Canvas</span>
          </div>

          <span className="text-zinc-600">/</span>

          {/* Project Switcher Select */}
          {allProjects.length > 0 ? (
            <select
              value={selectedProjectId}
              onChange={(e) => handleProjectSelect(e.target.value)}
              className="bg-[#14141a] border border-[#23232c] text-xs font-mono text-zinc-100 rounded-md px-2.5 py-1 outline-none focus:border-emerald-500/50"
            >
              {allProjects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.topology_type})
                </option>
              ))}
            </select>
          ) : (
            <span className="text-xs font-mono text-zinc-500">No projects saved yet</span>
          )}

          {activeProject && (
            <div className="flex items-center gap-2">
              <StatusBadge status={activeProject.status} />
              <StatusBadge status={activeProject.topology_type} type="type" />
            </div>
          )}
        </div>

        <div className="flex items-center gap-3">
          {activeProject && (
            <div className="text-xs font-mono text-zinc-400 hidden sm:block">
              <span className="text-emerald-400">{activeProject.device_count}</span> devices detected
            </div>
          )}

          <button
            onClick={onNavigateToNewProject}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#16161f] hover:bg-[#20202c] border border-[#262633] text-xs font-mono text-zinc-300 transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            New Canvas
          </button>
        </div>
      </div>

      {/* Main Canvas Area */}
      <div className="flex-1 relative overflow-hidden">
        <TopologyCanvas
          project={activeProject}
          onProjectUpdated={(updated) => {
            setActiveProject(updated);
            onProjectUpdated(updated);
          }}
          onNavigateToSettings={onNavigateToSettings}
        />
      </div>
    </div>
  );
};
