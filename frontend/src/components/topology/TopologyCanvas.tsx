import React, { useState, useCallback, useMemo } from 'react';
import {
  ReactFlow,
  MiniMap,
  Controls,
  Background,
  useNodesState,
  useEdgesState,
  addEdge,
  BackgroundVariant,
} from '@xyflow/react';
import type { Connection, Edge, Node } from '@xyflow/react';
import { NetworkNode } from './custom-nodes/NetworkNode';
import { ValidationDrawer } from './ValidationDrawer';
import { IntelligenceDrawer } from './IntelligenceDrawer';
import { PacketTracerBuildModal } from './PacketTracerBuildModal';
import { AutonomousNetworkEngineerModal } from '../autonomous/AutonomousNetworkEngineerModal';
import { intelligenceApi } from '../../api/intelligence';
import type { TopologyIntelligenceReport, IntelligenceFinding } from '../../types/intelligence';
import {
  Save,
  Server,
  Router as RouterIcon,
  Cpu,
  Monitor,
  Shield,
  Layers,
  Cloud,
  Code,
  Check,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Sparkles,
  Boxes,
  Brain,
} from 'lucide-react';
import type { UNTMTopology, DeviceRole, ValidationResult } from '../../types/untm';
import type { Project } from '../../types/project';
import { nacApi } from '../../api/projects';

const nodeTypes = {
  networkNode: NetworkNode,
};

interface TopologyCanvasProps {
  project?: Project | null;
  onProjectUpdated?: (updated: Project) => void;
  onNavigateToSettings?: () => void;
}

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({
  project,
  onProjectUpdated,
  onNavigateToSettings,
}) => {
  // Convert project topology_data to initial nodes & edges if present
  const initialNodes: Node[] = useMemo(() => {
    if (project?.topology_data?.devices && project.topology_data.devices.length > 0) {
      return project.topology_data.devices.map((dev) => ({
        id: dev.id,
        type: 'networkNode',
        position: dev.position || { x: 250, y: 150 },
        data: {
          label: dev.hostname || dev.name || dev.id,
          hostname: dev.hostname || dev.name || dev.id,
          deviceRole: dev.device_role || dev.device_type || 'router',
          model: dev.model || 'Generic',
          managementIp: dev.management_ip,
          ipAddress: dev.interfaces?.[0]?.ipv4_address || dev.interfaces?.[0]?.ip_address,
          interfaceCount: dev.interfaces?.length || 0,
        },
      }));
    }
    // Default starter topology if empty
    return [
      {
        id: 'R1',
        type: 'networkNode',
        position: { x: 150, y: 180 },
        data: { label: 'R1-Edge', hostname: 'R1-Edge', deviceRole: 'router' as DeviceRole, model: 'Cisco 2911', ipAddress: '192.168.1.1/24', interfaceCount: 2 },
      },
      {
        id: 'SW1',
        type: 'networkNode',
        position: { x: 420, y: 180 },
        data: { label: 'SW1-Core', hostname: 'SW1-Core', deviceRole: 'switch_l2' as DeviceRole, model: 'Cisco 2960', ipAddress: 'VLAN 1', interfaceCount: 24 },
      },
      {
        id: 'PC1',
        type: 'networkNode',
        position: { x: 680, y: 180 },
        data: { label: 'Host-PC1', hostname: 'Host-PC1', deviceRole: 'pc_host' as DeviceRole, model: 'Workstation', ipAddress: '192.168.1.50/24', interfaceCount: 1 },
      },
    ];
  }, [project]);

  const initialEdges: Edge[] = useMemo(() => {
    if (project?.topology_data?.connections && project.topology_data.connections.length > 0) {
      return project.topology_data.connections.map((conn) => {
        const dest = conn.destination_device_id || conn.target_device_id || '';
        const srcIntf = conn.source_interface || 'eth0';
        const destIntf = conn.destination_interface || conn.target_interface || 'eth0';
        return {
          id: conn.id,
          source: conn.source_device_id,
          target: dest,
          label: `${srcIntf} ↔ ${destIntf}`,
          style: { stroke: '#10b981', strokeWidth: 2 },
        };
      });
    }
    return [
      { id: 'e-r1-sw1', source: 'R1', target: 'SW1', label: 'Gi0/0 ↔ Fa0/1', style: { stroke: '#10b981', strokeWidth: 2 } },
      { id: 'e-sw1-pc1', source: 'SW1', target: 'PC1', label: 'Fa0/2 ↔ Eth0', style: { stroke: '#06b6d4', strokeWidth: 2 } },
    ];
  }, [project]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  // Synchronize canvas nodes and edges whenever project or topology_data updates
  React.useEffect(() => {
    setNodes(initialNodes);
    setEdges(initialEdges);
  }, [initialNodes, initialEdges, setNodes, setEdges]);

  const [showJsonModal, setShowJsonModal] = useState(false);

  const [saveSuccess, setSaveSuccess] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  // Validation Drawer State
  const [isValidationOpen, setIsValidationOpen] = useState(false);
  const [validationResult, setValidationResult] = useState<ValidationResult | null>(null);
  const [isValidating, setIsValidating] = useState(false);

  // Intelligence Engine State (Task 05)
  const [isIntelligenceOpen, setIsIntelligenceOpen] = useState(false);
  const [intelligenceReport, setIntelligenceReport] = useState<TopologyIntelligenceReport | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [selectedFinding, setSelectedFinding] = useState<IntelligenceFinding | null>(null);

  // Packet Tracer Device Creation Build Modal (Task 08)
  const [isBuildModalOpen, setIsBuildModalOpen] = useState(false);

  // Autonomous Network Engineer Modal (Task 12)
  const [isAutonomousModalOpen, setIsAutonomousModalOpen] = useState(false);

  const onConnect = useCallback(
    (params: Connection) => setEdges((eds) => addEdge({ ...params, style: { stroke: '#10b981', strokeWidth: 2 } }, eds)),
    [setEdges]
  );

  const addDevice = (role: DeviceRole) => {
    const idPrefix = {
      router: 'R',
      switch_l2: 'SW',
      switch_l3: 'MSW',
      switch: 'SW',
      firewall: 'FW',
      server: 'SRV',
      pc_host: 'PC',
      host: 'PC',
      cloud: 'CLOUD',
      access_point: 'AP',
      unknown: 'DEV',
    }[role] || 'DEV';

    const count = nodes.filter((n) => n.id.startsWith(idPrefix)).length + 1;
    const newId = `${idPrefix}${count}`;
    const newNode: Node = {
      id: newId,
      type: 'networkNode',
      position: {
        x: 200 + (nodes.length % 4) * 80,
        y: 100 + (nodes.length % 3) * 60,
      },
      data: {
        label: `${newId}`,
        hostname: `${newId}`,
        deviceRole: role,
        deviceType: role,
        model:
          role === 'router'
            ? 'Cisco 2911'
            : role === 'switch_l3'
            ? 'Cisco 3850'
            : role === 'switch_l2' || role === 'switch'
            ? 'Cisco 2960'
            : role === 'firewall'
            ? 'Cisco ASAv'
            : role === 'server'
            ? 'Ubuntu Server'
            : 'Host/PC',
        interfaceCount: 1,
      },
    };
    setNodes((nds) => [...nds, newNode]);
  };

  const generateUntmJson = (): UNTMTopology => {
    return {
      schema_version: '1.1.0',
      version: '1.1.0',
      name: project?.name || 'Network Topology',
      description: project?.description || undefined,
      devices: nodes.map((node) => ({
        id: node.id,
        hostname: (node.data.hostname as string) || (node.data.label as string) || node.id,
        name: (node.data.label as string) || node.id,
        device_role: (node.data.deviceRole as DeviceRole) || (node.data.deviceType as DeviceRole) || 'router',
        device_type: (node.data.deviceRole as DeviceRole) || (node.data.deviceType as DeviceRole) || 'router',
        model: (node.data.model as string) || undefined,
        position: { x: node.position.x, y: node.position.y },
        interfaces: [
          {
            id: 'eth0',
            name: 'GigabitEthernet0/0',
            ipv4_address: (node.data.ipAddress as string)?.split('/')[0] || undefined,
            ipv4_prefix_len: (node.data.ipAddress as string)?.includes('/')
              ? parseInt((node.data.ipAddress as string).split('/')[1])
              : undefined,
            ip_address: (node.data.ipAddress as string) || undefined,
            admin_state: 'up',
            enabled: true,
          },
        ],
      })),
      connections: edges.map((edge) => ({
        id: edge.id,
        source_device_id: edge.source,
        source_interface: 'eth0',
        destination_device_id: edge.target,
        destination_interface: 'eth0',
        target_device_id: edge.target,
        target_interface: 'eth0',
        link_type: 'gigabit_ethernet',
        is_unresolved: false,
      })),
    };
  };

  const handleValidate = async () => {
    setIsValidating(true);
    setIsValidationOpen(true);
    try {
      const topo = generateUntmJson();
      const res = await nacApi.validateTopology(topo);
      setValidationResult(res);
    } catch (err) {
      console.error('Validation error:', err);
    } finally {
      setIsValidating(false);
    }
  };

  const handleAnalyze = async () => {
    setIsAnalyzing(true);
    setIsIntelligenceOpen(true);
    try {
      if (project?.id) {
        const report = await intelligenceApi.analyzeProject(project.id);
        setIntelligenceReport(report);
      } else {
        const topo = generateUntmJson();
        const report = await intelligenceApi.analyzeRawTopology(topo);
        setIntelligenceReport(report);
      }
    } catch (err) {
      console.error('Intelligence analysis error:', err);
    } finally {
      setIsAnalyzing(false);
    }
  };

  // Interactive Highlighting for Findings:
  // When a finding is selected, highlight affected devices & connections, dim the rest.
  const renderedNodes = useMemo(() => {
    if (!selectedFinding || selectedFinding.affected_device_ids.length === 0) {
      return nodes;
    }
    const affected = new Set(selectedFinding.affected_device_ids);
    return nodes.map((node) => {
      const isHighlighted = affected.has(node.id);
      return {
        ...node,
        className: isHighlighted
          ? 'ring-4 ring-cyan-400 rounded-2xl shadow-[0_0_25px_rgba(34,211,238,0.7)] scale-105 transition-all duration-200'
          : 'opacity-30 transition-all duration-200',
      };
    });
  }, [nodes, selectedFinding]);

  const renderedEdges = useMemo(() => {
    if (!selectedFinding) {
      return edges;
    }
    const affectedDevs = new Set(selectedFinding.affected_device_ids);
    const affectedConns = new Set(selectedFinding.affected_connection_ids);

    return edges.map((edge) => {
      const isHighlighted =
        affectedConns.has(edge.id) ||
        (affectedDevs.has(edge.source) && affectedDevs.has(edge.target));

      if (isHighlighted) {
        return {
          ...edge,
          style: { stroke: '#22d3ee', strokeWidth: 4, strokeDasharray: '6,6' },
          animated: true,
        };
      }
      return {
        ...edge,
        style: { stroke: '#20202b', strokeWidth: 1, opacity: 0.2 },
        animated: false,
      };
    });
  }, [edges, selectedFinding]);

  const handleSaveToBackend = async () => {
    if (!project) return;
    setIsSaving(true);
    try {
      const untmData = generateUntmJson();
      const updated = await nacApi.updateProject(project.id, {
        topology_data: untmData,
        device_count: nodes.length,
        connection_count: edges.length,
      });
      if (onProjectUpdated) {
        onProjectUpdated(updated);
      }
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
    } catch (err) {
      console.error('Failed to save project topology:', err);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="relative w-full h-full flex flex-col bg-[#09090c] overflow-hidden">
      {/* Top Toolbar */}
      <div className="h-12 bg-[#0e0e13] border-b border-[#202027] px-4 flex items-center justify-between z-10 overflow-x-auto">
        {/* Device Palette */}
        <div className="flex items-center gap-1.5 shrink-0">
          <span className="text-[10px] font-mono text-zinc-500 uppercase mr-1">Add:</span>
          <button
            onClick={() => addDevice('router')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-emerald-400 transition-colors"
          >
            <RouterIcon className="w-3.5 h-3.5" />
            Router
          </button>
          <button
            onClick={() => addDevice('switch_l2')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-cyan-400 transition-colors"
          >
            <Cpu className="w-3.5 h-3.5" />
            L2 Switch
          </button>
          <button
            onClick={() => addDevice('switch_l3')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-blue-400 transition-colors"
          >
            <Layers className="w-3.5 h-3.5" />
            L3 Switch
          </button>
          <button
            onClick={() => addDevice('firewall')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-rose-400 transition-colors"
          >
            <Shield className="w-3.5 h-3.5" />
            Firewall
          </button>
          <button
            onClick={() => addDevice('pc_host')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-amber-400 transition-colors"
          >
            <Monitor className="w-3.5 h-3.5" />
            Host
          </button>
          <button
            onClick={() => addDevice('server')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-indigo-400 transition-colors"
          >
            <Server className="w-3.5 h-3.5" />
            Server
          </button>
          <button
            onClick={() => addDevice('cloud')}
            className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-sky-400 transition-colors"
          >
            <Cloud className="w-3.5 h-3.5" />
            Cloud
          </button>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2 shrink-0 ml-4">
          {/* Validation Trigger Button */}
          <button
            onClick={handleValidate}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#16161f] hover:bg-[#20202d] border border-[#252536] text-xs font-mono text-zinc-300 transition-colors"
          >
            {validationResult ? (
              validationResult.is_valid ? (
                validationResult.total_warnings > 0 ? (
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                ) : (
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                )
              ) : (
                <ShieldAlert className="w-3.5 h-3.5 text-rose-400" />
              )
            ) : (
              <ShieldCheck className="w-3.5 h-3.5 text-zinc-400" />
            )}
            <span>Validate</span>
            {validationResult && (
              <span
                className={`px-1.5 py-0.2 rounded text-[10px] ${
                  validationResult.is_valid
                    ? validationResult.total_warnings > 0
                      ? 'bg-amber-950 text-amber-300'
                      : 'bg-emerald-950 text-emerald-300'
                    : 'bg-rose-950 text-rose-300'
                }`}
              >
                {validationResult.total_errors > 0
                  ? `${validationResult.total_errors} err`
                  : validationResult.total_warnings > 0
                  ? `${validationResult.total_warnings} warn`
                  : 'clean'}
              </span>
            )}
          </button>

          {/* Intelligence Engine Trigger Button */}
          <button
            onClick={handleAnalyze}
            disabled={isAnalyzing}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#16161f] hover:bg-[#20202d] border border-[#252536] text-xs font-mono text-zinc-200 transition-colors"
          >
            <Sparkles className={`w-3.5 h-3.5 ${isAnalyzing ? 'animate-spin text-cyan-400' : 'text-cyan-400'}`} />
            <span>Intelligence</span>
            {intelligenceReport ? (
              <span
                className={`px-1.5 py-0.2 rounded text-[10px] font-bold ${
                  intelligenceReport.overall_health_score >= 85
                    ? 'bg-emerald-950/80 text-emerald-300 border border-emerald-800/40'
                    : intelligenceReport.overall_health_score >= 70
                    ? 'bg-cyan-950/80 text-cyan-300 border border-cyan-800/40'
                    : intelligenceReport.overall_health_score >= 50
                    ? 'bg-amber-950/80 text-amber-300 border border-amber-800/40'
                    : 'bg-rose-950/80 text-rose-300 border border-rose-800/40'
                }`}
              >
                {intelligenceReport.overall_health_score}/100
              </span>
            ) : (
              <span className="px-1.5 py-0.2 rounded bg-cyan-950/50 text-cyan-400 text-[10px]">
                Run
              </span>
            )}
          </button>

          {/* Packet Tracer Device Creation Trigger Button (Task 08) */}
          <button
            onClick={() => setIsBuildModalOpen(true)}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#16161f] hover:bg-[#20202d] border border-emerald-800/40 hover:border-emerald-500/50 text-xs font-mono text-emerald-300 transition-colors"
            title="Build devices in Cisco Packet Tracer workspace"
          >
            <Boxes className="w-3.5 h-3.5 text-emerald-400" />
            <span>Build in Packet Tracer</span>
          </button>

          {/* Autonomous Network Engineer Trigger Button (Task 12) */}
          <button
            onClick={() => setIsAutonomousModalOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1 rounded bg-gradient-to-r from-cyan-950/90 to-indigo-950/90 hover:from-cyan-900 hover:to-indigo-900 border border-cyan-500/60 hover:border-cyan-400 text-xs font-mono text-cyan-200 transition-all font-semibold shadow-sm shadow-cyan-950"
            title="Autonomous Network Engineer: Intent, Design, Deployment, Verification & Self-Healing"
          >
            <Brain className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
            <span>Autonomous Engineer</span>
          </button>



          <button
            onClick={() => setShowJsonModal(true)}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#16161d] hover:bg-[#20202a] border border-[#252530] text-xs font-mono text-zinc-300 transition-colors"
          >
            <Code className="w-3.5 h-3.5 text-zinc-400" />
            UNTM JSON
          </button>

          {project && (
            <button
              onClick={handleSaveToBackend}
              disabled={isSaving}
              className="flex items-center gap-1.5 px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-zinc-950 font-medium text-xs font-mono transition-colors"
            >
              {saveSuccess ? (
                <>
                  <Check className="w-3.5 h-3.5 stroke-[3]" />
                  Saved!
                </>
              ) : (
                <>
                  <Save className="w-3.5 h-3.5" />
                  {isSaving ? 'Saving...' : 'Save Topology'}
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Main Flow Canvas */}
      <div className="flex-1 w-full h-full">
        <ReactFlow
          nodes={renderedNodes}
          edges={renderedEdges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          nodeTypes={nodeTypes}
          fitView
          className="bg-[#08080a]"
        >
          <Background variant={BackgroundVariant.Dots} gap={16} size={1} color="#20202b" />
          <Controls position="bottom-right" />
          <MiniMap
            position="bottom-left"
            nodeColor="#272733"
            maskColor="rgba(8, 8, 10, 0.7)"
            className="!bg-[#111116] !border !border-[#23232b] !rounded-lg"
          />
        </ReactFlow>
      </div>

      {/* Slide-over Validation Drawer */}
      <ValidationDrawer
        isOpen={isValidationOpen}
        onClose={() => setIsValidationOpen(false)}
        result={validationResult}
        isValidating={isValidating}
        onRevalidate={handleValidate}
      />

      {/* Slide-over Network Intelligence Drawer (Task 05) */}
      <IntelligenceDrawer
        isOpen={isIntelligenceOpen}
        onClose={() => {
          setIsIntelligenceOpen(false);
          setSelectedFinding(null);
        }}
        report={intelligenceReport}
        isAnalyzing={isAnalyzing}
        onReanalyze={handleAnalyze}
        selectedFinding={selectedFinding}
        onSelectFinding={setSelectedFinding}
      />


      {/* UNTM JSON Modal */}
      {showJsonModal && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#101015] border border-[#262633] rounded-xl max-w-2xl w-full max-h-[80vh] flex flex-col shadow-2xl">
            <div className="p-4 border-b border-[#20202a] flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-zinc-100 font-mono">
                  Universal Network Topology Model (UNTM v1.1.0)
                </h3>
                <p className="text-xs text-zinc-400">Standardized platform-agnostic topology JSON representation</p>
              </div>
              <button
                onClick={() => setShowJsonModal(false)}
                className="text-zinc-400 hover:text-zinc-200 text-sm font-mono"
              >
                ✕
              </button>
            </div>
            <div className="p-4 flex-1 overflow-auto">
              <pre className="text-xs font-mono text-emerald-400 bg-[#08080b] p-3 rounded-lg border border-[#1b1b24] overflow-x-auto">
                {JSON.stringify(generateUntmJson(), null, 2)}
              </pre>
            </div>
            <div className="p-4 border-t border-[#20202a] flex justify-end">
              <button
                onClick={() => setShowJsonModal(false)}
                className="px-4 py-1.5 rounded-lg bg-[#181822] text-xs font-mono text-zinc-300 hover:bg-[#222230]"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Packet Tracer Device Creation Modal (Task 08) */}
      <PacketTracerBuildModal
        isOpen={isBuildModalOpen}
        onClose={() => setIsBuildModalOpen(false)}
        project={project ?? null}
        onNavigateToSettings={onNavigateToSettings}
      />

      {/* Autonomous Network Engineer Core Modal (Task 12) */}
      {project && (
        <AutonomousNetworkEngineerModal
          isOpen={isAutonomousModalOpen}
          onClose={() => setIsAutonomousModalOpen(false)}
          projectId={project.id}
          projectName={project.name}
        />
      )}
    </div>
  );
};
