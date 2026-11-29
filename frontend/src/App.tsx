import React, { useState, useEffect, useCallback } from 'react';
import { Sidebar } from './components/layout/Sidebar';
import type { NavTab } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { Dashboard } from './pages/Dashboard';
import { NewProject } from './pages/NewProject';
import { ImportCenter } from './pages/ImportCenter';
import { TopologyWorkspace } from './pages/TopologyWorkspace';
import { DeviceInventory } from './pages/DeviceInventory';
import { PNETLabAutomation } from './pages/PNETLabAutomation';
import { Settings } from './pages/Settings';
import type { Project, HealthStatus } from './types/project';
import { nacApi } from './api/projects';

export const App: React.FC = () => {
  const [currentTab, setCurrentTab] = useState<NavTab>('dashboard');
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);

  const fetchHealth = useCallback(async () => {
    setHealthLoading(true);
    try {
      const data = await nacApi.getHealth();
      setHealth(data);
    } catch {
      setHealth({
        status: 'offline',
        service: 'nac-backend',
        version: '0.1.0',
        database: 'disconnected',
        environment: 'unknown',
      });
    } finally {
      setHealthLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
    // Periodically poll health every 30 seconds
    const interval = setInterval(fetchHealth, 30000);
    return () => clearInterval(interval);
  }, [fetchHealth]);

  const handleSelectProjectFromDashboard = (project: Project) => {
    setActiveProject(project);
    setCurrentTab('topology');
  };

  const handleProjectCreated = (newProject: Project) => {
    setActiveProject(newProject);
    setCurrentTab('topology');
  };

  const getPageTitle = (): { title: string; subtitle?: string } => {
    switch (currentTab) {
      case 'dashboard':
        return {
          title: 'System Dashboard',
          subtitle: 'Network topology monitoring and project overview',
        };
      case 'new-project':
        return {
          title: 'Initialize Project',
          subtitle: 'Create a new topology workspace or import network diagram',
        };
      case 'import-center':
        return {
          title: 'Import Center',
          subtitle: 'Local file ingestion engine for images, PNETLab (.unl), and Packet Tracer (.pkt)',
        };
      case 'topology':
        return {
          title: activeProject ? `Topology: ${activeProject.name}` : 'Topology Workspace',
          subtitle: 'Interactive UNTM canvas & device interconnect mapping',
        };
      case 'inventory':
        return {
          title: 'Device Inventory',
          subtitle: 'Hardware platforms, IP address plans, and interface table',
        };
      case 'pnetlab-automation':
        return {
          title: 'PNETLab Autonomous Automation',
          subtitle: 'End-to-end topology understanding, lab provisioning, config deployment & self-recovery',
        };
      case 'settings':
        return {
          title: 'Settings & Diagnostics',
          subtitle: 'Local engine configuration and Phase 1 compliance checks',
        };
    }
  };

  const { title, subtitle } = getPageTitle();

  return (
    <div className="flex h-screen w-screen bg-[#08080a] text-zinc-100 overflow-hidden">
      {/* Sidebar Navigation */}
      <Sidebar
        currentTab={currentTab}
        onSelectTab={setCurrentTab}
        activeProjectName={activeProject?.name}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Header */}
        <Header
          title={title}
          subtitle={subtitle}
          health={health}
          healthLoading={healthLoading}
          onRefreshHealth={fetchHealth}
          onQuickNewProject={() => setCurrentTab('new-project')}
        />

        {/* Viewport Page Content */}
        <main className="flex-1 overflow-y-auto">
          {currentTab === 'dashboard' && (
            <Dashboard
              onNavigateToNewProject={() => setCurrentTab('new-project')}
              onNavigateToImport={() => setCurrentTab('import-center')}
              onSelectProject={handleSelectProjectFromDashboard}
            />
          )}

          {currentTab === 'new-project' && (
            <NewProject
              onProjectCreated={handleProjectCreated}
              onCancel={() => setCurrentTab('dashboard')}
            />
          )}

          {currentTab === 'import-center' && (
            <ImportCenter
              currentProject={activeProject}
              onNavigateToNewProject={() => setCurrentTab('new-project')}
              onOpenWorkspace={(project) => {
                setActiveProject(project);
                setCurrentTab('topology');
              }}
            />
          )}

          {currentTab === 'topology' && (
            <TopologyWorkspace
              currentProject={activeProject}
              onProjectUpdated={(updated) => setActiveProject(updated)}
              onNavigateToNewProject={() => setCurrentTab('new-project')}
              onNavigateToSettings={() => setCurrentTab('settings')}
            />
          )}

          {currentTab === 'inventory' && (
            <DeviceInventory currentProject={activeProject} />
          )}

          {currentTab === 'pnetlab-automation' && (
            <PNETLabAutomation />
          )}

          {currentTab === 'settings' && (
            <Settings health={health} onRefreshHealth={fetchHealth} />
          )}
        </main>
      </div>
    </div>
  );
};

export default App;
