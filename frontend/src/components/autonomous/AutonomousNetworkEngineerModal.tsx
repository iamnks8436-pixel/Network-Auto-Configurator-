import React, { useState, useEffect, useRef } from 'react';
import {
  Brain,
  Shield,
  Zap,
  Play,
  Pause,
  CheckCircle2,
  AlertTriangle,
  FileCode,
  Activity,
  Terminal,
  Save,
  Server,
  Layers,
  Sparkles,
  X,
  FileCheck,
  Network,
  GitBranch,
} from 'lucide-react';
import type {
  AutonomyMode,
  InterpretedIntent,
  CapabilityAuditReport,
  NetworkDesign,
  DeploymentPlan,
  AutonomousDeploymentStatus,
  AutonomousDeploymentReport,
} from '../../types/autonomous';
import type {
  RoutingProtocolType,
  RoutingTopologyPlan,
  RoutingOperationalState,
} from '../../types/routing';
import {
  interpretObjective,
  auditCapabilities,
  generateDesign,
  generatePlan,
  startDeployment,
  getDeploymentStatus,
  approveDeployment,
  cancelDeployment,
  getDeploymentReport,
  savePacketTracerProject,
} from '../../api/autonomous';
import {
  planRouting,
  verifyLiveRouting,
  applyRoutingPlan,
} from '../../api/routing';

interface AutonomousNetworkEngineerModalProps {
  isOpen: boolean;
  onClose: () => void;
  projectId: string;
  projectName: string;
}

const PRESET_OBJECTIVES = [
  {
    title: 'OSPF Dynamic Routing Area 0',
    prompt:
      'Configure OSPF Area 0 routing across core routers with automatic router IDs and passive-interface on LAN segments. Ensure full IP reachability.',
  },
  {
    title: 'RIPv2 Dynamic Routing with LAN Passive Interfaces',
    prompt:
      'Configure RIPv2 dynamic routing across all routers with no auto-summary and passive-interface on access LAN interfaces.',
  },
  {
    title: 'Primary Static with Floating Backup Routes',
    prompt:
      'Deploy deterministic static routing with default gateways and floating backup static routes (AD 200) for redundant link failover.',
  },
  {
    title: 'Enterprise Campus Segmentation & PVST+',
    prompt:
      'Configure VLAN 10 for Staff and VLAN 20 for Students on switches, enable Rapid PVST+ loop prevention, and establish inter-VLAN routing.',
  },
];

export const AutonomousNetworkEngineerModal: React.FC<AutonomousNetworkEngineerModalProps> = ({
  isOpen,
  onClose,
  projectId,
  projectName,
}) => {
  const [activeTab, setActiveTab] = useState<'studio' | 'routing' | 'plan' | 'live' | 'diagnostics' | 'report'>('studio');
  const [objectiveText, setObjectiveText] = useState(
    'Configure deterministic static routing and default gateway paths across all devices. Verify 100% end-to-end reachability.'
  );
  const [autonomyMode, setAutonomyMode] = useState<AutonomyMode>('APPROVAL_REQUIRED');
  const [autoSaveProject, setAutoSaveProject] = useState(true);

  // Routing Protocol Studio states (Task 13)
  const [selectedRoutingProto, setSelectedRoutingProto] = useState<RoutingProtocolType>('STATIC');
  const [enableFloatingBackup, setEnableFloatingBackup] = useState(true);
  const [floatingDistance, setFloatingDistance] = useState(200);
  const [enablePassiveInterfaces, setEnablePassiveInterfaces] = useState(true);
  const [routingPlan, setRoutingPlan] = useState<RoutingTopologyPlan | null>(null);
  const [liveRoutingStates, setLiveRoutingStates] = useState<RoutingOperationalState[] | null>(null);
  const [routingOpMsg, setRoutingOpMsg] = useState<string | null>(null);

  // Data states
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [intent, setIntent] = useState<InterpretedIntent | null>(null);
  const [capabilities, setCapabilities] = useState<CapabilityAuditReport | null>(null);
  const [design, setDesign] = useState<NetworkDesign | null>(null);
  const [plan, setPlan] = useState<DeploymentPlan | null>(null);
  const [deploymentStatus, setDeploymentStatus] = useState<AutonomousDeploymentStatus | null>(null);
  const [report, setReport] = useState<AutonomousDeploymentReport | null>(null);
  const [manualSaveMsg, setManualSaveMsg] = useState<string | null>(null);

  const logsEndRef = useRef<HTMLDivElement>(null);
  const pollingTimerRef = useRef<any>(null);

  // Initial load: capabilities audit
  useEffect(() => {
    if (isOpen && projectId) {
      loadCapabilities();
    }
    return () => {
      if (pollingTimerRef.current) clearInterval(pollingTimerRef.current);
    };
  }, [isOpen, projectId]);

  // Auto-scroll logs
  useEffect(() => {
    if (activeTab === 'live') {
      logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [deploymentStatus?.logs, activeTab]);

  const loadCapabilities = async () => {
    try {
      setLoading(true);
      const cap = await auditCapabilities(projectId);
      setCapabilities(cap);
    } catch (e: any) {
      setError(e.message || 'Failed to load device capabilities.');
    } finally {
      setLoading(false);
    }
  };

  const handleInterpretAndDesign = async () => {
    try {
      setLoading(true);
      setError(null);
      const req = {
        project_id: projectId,
        objective_text: objectiveText,
        autonomy_mode: autonomyMode,
        auto_save_project: autoSaveProject,
      };

      const [parsedIntent, genDesign, genPlan] = await Promise.all([
        interpretObjective(req),
        generateDesign(req),
        generatePlan(req),
      ]);

      setIntent(parsedIntent);
      setDesign(genDesign);
      setPlan(genPlan);
      setActiveTab('plan');
    } catch (e: any) {
      setError(e.message || 'Error generating network design and plan.');
    } finally {
      setLoading(false);
    }
  };

  const handleStartDeployment = async () => {
    try {
      setLoading(true);
      setError(null);
      const req = {
        project_id: projectId,
        objective_text: objectiveText,
        autonomy_mode: autonomyMode,
        auto_save_project: autoSaveProject,
      };

      const st = await startDeployment(req);
      setDeploymentStatus(st);
      setActiveTab('live');

      // Start status polling
      startPolling(st.deployment_id);
    } catch (e: any) {
      setError(e.message || 'Failed to launch deployment.');
    } finally {
      setLoading(false);
    }
  };

  const startPolling = (depId: string) => {
    if (pollingTimerRef.current) clearInterval(pollingTimerRef.current);

    pollingTimerRef.current = setInterval(async () => {
      try {
        const current = await getDeploymentStatus(depId);
        setDeploymentStatus(current);

        if (!current.is_active) {
          clearInterval(pollingTimerRef.current);
          pollingTimerRef.current = null;
          // Load final report
          try {
            const finalRep = await getDeploymentReport(depId);
            setReport(finalRep);
          } catch {
            // report might still be assembling
          }
        }
      } catch (err) {
        console.error('Polling error:', err);
      }
    }, 1500);
  };

  const handleApprove = async () => {
    if (!deploymentStatus) return;
    try {
      await approveDeployment(deploymentStatus.deployment_id);
    } catch (e: any) {
      setError(e.message || 'Failed to approve deployment.');
    }
  };

  const handleCancel = async () => {
    if (!deploymentStatus) return;
    try {
      await cancelDeployment(deploymentStatus.deployment_id);
    } catch (e: any) {
      setError(e.message || 'Failed to cancel deployment.');
    }
  };

  const handleSavePkt = async () => {
    try {
      setLoading(true);
      setManualSaveMsg(null);
      const res = await savePacketTracerProject(projectId);
      setManualSaveMsg(`Project saved successfully! (${(res.file_size_bytes / 1024).toFixed(1)} KB) -> ${res.file_path}`);
    } catch (e: any) {
      setError(e.message || 'Failed to save Packet Tracer project.');
    } finally {
      setLoading(false);
    }
  };

  const handlePlanRouting = async () => {
    try {
      setLoading(true);
      setError(null);
      setRoutingOpMsg(null);
      const res = await planRouting({
        project_id: projectId,
        protocol: selectedRoutingProto,
        enable_floating_backup: enableFloatingBackup,
        floating_distance: floatingDistance,
        enable_passive_interfaces: enablePassiveInterfaces,
      });
      setRoutingPlan(res);
      setRoutingOpMsg(`Generated routing plan with ${Object.keys(res.router_profiles).length} router profiles.`);
    } catch (e: any) {
      setError(e.message || 'Failed to generate routing plan.');
    } finally {
      setLoading(false);
    }
  };

  const handleApplyRouting = async () => {
    try {
      setLoading(true);
      setError(null);
      setRoutingOpMsg(null);
      const res = await applyRoutingPlan({
        project_id: projectId,
        protocol: selectedRoutingProto,
        enable_floating_backup: enableFloatingBackup,
        floating_distance: floatingDistance,
      });
      setRoutingOpMsg(
        `Applied ${res.operations_applied}/${res.total_operations} routing operations to Packet Tracer. (Status: ${res.status})`
      );
    } catch (e: any) {
      setError(e.message || 'Failed to apply routing operations to Packet Tracer.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyRouting = async () => {
    try {
      setLoading(true);
      setError(null);
      setRoutingOpMsg(null);
      const states = await verifyLiveRouting({
        project_id: projectId,
        protocol: selectedRoutingProto,
      });
      setLiveRoutingStates(states);
      const totalRoutes = states.reduce((acc, s) => acc + s.installed_routes.length, 0);
      setRoutingOpMsg(`Inspected ${states.length} routers. Total installed routing table entries: ${totalRoutes}.`);
    } catch (e: any) {
      setError(e.message || 'Failed to query live routing state.');
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  const isAwaitingApproval = deploymentStatus?.state === 'AWAITING_APPROVAL';

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <div className="relative flex flex-col w-full max-w-6xl h-[92vh] bg-slate-900 border border-slate-700/80 rounded-2xl shadow-2xl overflow-hidden text-slate-100">
        {/* Top Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800 bg-slate-950/60">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-tr from-cyan-600 to-indigo-600 text-white shadow-lg shadow-cyan-500/20">
              <Brain className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-xl font-bold bg-gradient-to-r from-cyan-400 to-indigo-400 bg-clip-text text-transparent">
                  Autonomous Network Engineer Core
                </h2>
                <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded-full bg-cyan-950 text-cyan-400 border border-cyan-800">
                  Task 12 Verified
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Project: <span className="text-slate-200 font-medium">{projectName}</span> | Target: Cisco Packet Tracer 9.0
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Autonomy Mode Badge */}
            <div className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-800 border border-slate-700 text-xs">
              <Shield className="w-3.5 h-3.5 text-indigo-400" />
              <span className="text-slate-400">Policy:</span>
              <span className="font-semibold text-indigo-300">{autonomyMode}</span>
            </div>

            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Global Alert Bar if Error */}
        {error && (
          <div className="flex items-center justify-between px-6 py-2.5 bg-rose-950/80 border-b border-rose-800 text-rose-300 text-xs">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-400 flex-shrink-0" />
              <span>{error}</span>
            </div>
            <button onClick={() => setError(null)} className="text-rose-400 hover:text-rose-200">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Nav Tabs */}
        <div className="flex items-center px-6 border-b border-slate-800 bg-slate-950/30 gap-1 overflow-x-auto">
          <button
            onClick={() => setActiveTab('studio')}
            className={`flex items-center gap-2 py-3 px-4 border-b-2 text-xs font-medium transition-colors ${
              activeTab === 'studio'
                ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
            }`}
          >
            <Sparkles className="w-4 h-4" />
            Objective & Design Studio
          </button>

          <button
            onClick={() => setActiveTab('routing')}
            className={`flex items-center gap-2 py-3 px-4 border-b-2 text-xs font-medium transition-colors ${
              activeTab === 'routing'
                ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
            }`}
          >
            <Network className="w-4 h-4" />
            Routing Protocol Studio
          </button>

          <button
            onClick={() => setActiveTab('plan')}
            className={`flex items-center gap-2 py-3 px-4 border-b-2 text-xs font-medium transition-colors ${
              activeTab === 'plan'
                ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
            }`}
          >
            <FileCode className="w-4 h-4" />
            Deployment Plan ({plan ? plan.total_operations : 0})
          </button>

          <button
            onClick={() => setActiveTab('live')}
            className={`flex items-center gap-2 py-3 px-4 border-b-2 text-xs font-medium transition-colors relative ${
              activeTab === 'live'
                ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
            }`}
          >
            <Activity className="w-4 h-4" />
            Live Execution & Health
            {deploymentStatus?.is_active && (
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping absolute top-2 right-2" />
            )}
          </button>

          <button
            onClick={() => setActiveTab('diagnostics')}
            className={`flex items-center gap-2 py-3 px-4 border-b-2 text-xs font-medium transition-colors ${
              activeTab === 'diagnostics'
                ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
            }`}
          >
            <Zap className="w-4 h-4" />
            Diagnosis & Repairs
          </button>

          <button
            onClick={() => setActiveTab('report')}
            className={`flex items-center gap-2 py-3 px-4 border-b-2 text-xs font-medium transition-colors ${
              activeTab === 'report'
                ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
            }`}
          >
            <FileCheck className="w-4 h-4" />
            Audit Report & Save
          </button>
        </div>

        {/* Tab Content Area */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* TAB 1: STUDIO */}
          {activeTab === 'studio' && (
            <div className="space-y-6 max-w-5xl mx-auto">
              {/* Objective Input */}
              <div className="bg-slate-800/60 border border-slate-700/80 rounded-xl p-5 space-y-4 shadow-lg">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-semibold text-slate-200 flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-cyan-400" />
                    Network Requirement Intent (Natural Language or Structured)
                  </label>
                  <span className="text-xs text-slate-400">Describe what network you want configured</span>
                </div>

                <textarea
                  value={objectiveText}
                  onChange={(e) => setObjectiveText(e.target.value)}
                  rows={3}
                  className="w-full bg-slate-950/80 border border-slate-700 rounded-lg p-3 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-cyan-500 font-mono"
                  placeholder="e.g. Configure OSPF area 0 across all core routers. Assign IP subnets and verify 100% reachability."
                />

                {/* Presets */}
                <div className="space-y-1.5">
                  <div className="text-xs font-medium text-slate-400">Quick Objective Presets:</div>
                  <div className="flex flex-wrap gap-2">
                    {PRESET_OBJECTIVES.map((p, idx) => (
                      <button
                        key={idx}
                        onClick={() => setObjectiveText(p.prompt)}
                        className="px-2.5 py-1 text-xs rounded-md bg-slate-700/60 hover:bg-slate-700 text-slate-300 border border-slate-600 transition-colors text-left"
                      >
                        {p.title}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Autonomy Mode Selector */}
                <div className="pt-3 border-t border-slate-700/60 grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div
                    onClick={() => setAutonomyMode('PLAN_ONLY')}
                    className={`cursor-pointer p-3 rounded-lg border transition-all ${
                      autonomyMode === 'PLAN_ONLY'
                        ? 'bg-cyan-950/40 border-cyan-500 text-cyan-300'
                        : 'bg-slate-900/60 border-slate-700 text-slate-400 hover:border-slate-600'
                    }`}
                  >
                    <div className="font-semibold text-xs flex items-center gap-2">
                      <FileCode className="w-4 h-4" />
                      PLAN ONLY
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">
                      Generates designs and validation plans without modifying Packet Tracer.
                    </div>
                  </div>

                  <div
                    onClick={() => setAutonomyMode('APPROVAL_REQUIRED')}
                    className={`cursor-pointer p-3 rounded-lg border transition-all ${
                      autonomyMode === 'APPROVAL_REQUIRED'
                        ? 'bg-indigo-950/40 border-indigo-500 text-indigo-300'
                        : 'bg-slate-900/60 border-slate-700 text-slate-400 hover:border-slate-600'
                    }`}
                  >
                    <div className="font-semibold text-xs flex items-center gap-2">
                      <Shield className="w-4 h-4" />
                      APPROVAL REQUIRED (Default)
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">
                      Pauses at stages requiring user confirmation before deploying CLI changes.
                    </div>
                  </div>

                  <div
                    onClick={() => setAutonomyMode('AUTONOMOUS_LAB')}
                    className={`cursor-pointer p-3 rounded-lg border transition-all ${
                      autonomyMode === 'AUTONOMOUS_LAB'
                        ? 'bg-emerald-950/40 border-emerald-500 text-emerald-300'
                        : 'bg-slate-900/60 border-slate-700 text-slate-400 hover:border-slate-600'
                    }`}
                  >
                    <div className="font-semibold text-xs flex items-center gap-2">
                      <Zap className="w-4 h-4" />
                      AUTONOMOUS LAB
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">
                      Fully autonomous pipeline: design, deploy, verify, diagnose, and repair.
                    </div>
                  </div>
                </div>

                {/* Auto-Save Toggle */}
                <div className="flex items-center justify-between pt-2">
                  <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoSaveProject}
                      onChange={(e) => setAutoSaveProject(e.target.checked)}
                      className="rounded bg-slate-950 border-slate-700 text-cyan-500 focus:ring-cyan-500"
                    />
                    <span>Automatically save verified topology to Packet Tracer (.pkt) project</span>
                  </label>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={handleInterpretAndDesign}
                      disabled={loading || !objectiveText.trim()}
                      className="px-4 py-2 text-xs font-semibold rounded-lg bg-slate-700 hover:bg-slate-600 text-slate-200 transition-colors flex items-center gap-1.5"
                    >
                      <Layers className="w-4 h-4" />
                      Generate Plan Preview
                    </button>

                    <button
                      onClick={handleStartDeployment}
                      disabled={loading || !objectiveText.trim()}
                      className="px-4 py-2 text-xs font-semibold rounded-lg bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white shadow-lg shadow-cyan-600/20 transition-all flex items-center gap-1.5"
                    >
                      <Play className="w-4 h-4" />
                      Deploy Network
                    </button>
                  </div>
                </div>
              </div>

              {/* Hardware Capability Audit Card */}
              {capabilities && (
                <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
                      <Server className="w-4 h-4 text-indigo-400" />
                      Topology Device Capability Registry Audit
                    </h3>
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                        capabilities.is_compatible
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : 'bg-amber-950 text-amber-400 border border-amber-800'
                      }`}
                    >
                      {capabilities.is_compatible ? '100% Compatible' : 'Warnings Detected'}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                    {Object.entries(capabilities.device_capabilities).map(([devId, cap]) => (
                      <div key={devId} className="bg-slate-900/60 border border-slate-800 rounded-lg p-3 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-xs text-slate-200">{cap.model}</span>
                          <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                            {cap.device_type}
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {cap.supported_features.slice(0, 4).map((f) => (
                            <span key={f} className="text-[9px] px-1.5 py-0.5 rounded bg-cyan-950/60 text-cyan-300 border border-cyan-800/60">
                              {f}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB: ROUTING PROTOCOL STUDIO (Task 13) */}
          {activeTab === 'routing' && (
            <div className="space-y-6 max-w-5xl mx-auto">
              {/* Routing Header & Controls */}
              <div className="bg-slate-800/60 border border-slate-700/80 rounded-xl p-5 space-y-4 shadow-lg">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                      <Network className="w-4 h-4 text-cyan-400" />
                      Cisco Routing Protocol Automation Studio
                    </h3>
                    <p className="text-xs text-slate-400">
                      Design, configure, and inspect Static, Floating, RIPv2, OSPF, and EIGRP routing across all routers.
                    </p>
                  </div>
                  <span className="text-xs px-2.5 py-1 rounded-full bg-cyan-950 text-cyan-400 border border-cyan-800 font-mono font-semibold">
                    Task 13 Modular Engine
                  </span>
                </div>

                {/* Protocol Selector Chips */}
                <div className="space-y-2">
                  <label className="text-xs font-semibold text-slate-300">Target Routing Protocol Family</label>
                  <div className="flex flex-wrap gap-2">
                    {[
                      { id: 'STATIC', label: 'Static & Default Routing', desc: 'Deterministic shortest paths' },
                      { id: 'FLOATING_STATIC', label: 'Floating Static Routes', desc: 'Redundant backup with higher AD' },
                      { id: 'RIP', label: 'RIPv2 Classless', desc: 'Split-horizon & no auto-summary' },
                      { id: 'OSPF', label: 'OSPFv2 Area 0', desc: 'Link-state dynamic routing' },
                      { id: 'EIGRP', label: 'EIGRP Classic', desc: 'Advanced distance vector' },
                    ].map((proto) => (
                      <button
                        key={proto.id}
                        type="button"
                        onClick={() => setSelectedRoutingProto(proto.id as RoutingProtocolType)}
                        className={`px-3 py-2 rounded-lg text-xs font-medium text-left transition-all border ${
                          selectedRoutingProto === proto.id
                            ? 'bg-cyan-950 border-cyan-500 text-cyan-200 shadow-sm shadow-cyan-900'
                            : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-slate-200 hover:bg-slate-800'
                        }`}
                      >
                        <div className="font-semibold">{proto.label}</div>
                        <div className="text-[10px] text-slate-400 opacity-80">{proto.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Advanced Options Bar */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-700/60">
                  <div className="flex items-center gap-3">
                    <input
                      type="checkbox"
                      id="chk-floating"
                      checked={enableFloatingBackup}
                      onChange={(e) => setEnableFloatingBackup(e.target.checked)}
                      className="rounded bg-slate-900 border-slate-700 text-cyan-600 focus:ring-cyan-500"
                    />
                    <label htmlFor="chk-floating" className="text-xs text-slate-300 flex items-center gap-1.5 cursor-pointer">
                      <span>Enable Floating Backup Routes</span>
                      <span className="text-[10px] text-slate-500">(AD:</span>
                      <input
                        type="number"
                        min={2}
                        max={254}
                        value={floatingDistance}
                        onChange={(e) => setFloatingDistance(Number(e.target.value))}
                        disabled={!enableFloatingBackup}
                        className="w-14 px-1.5 py-0.5 text-xs bg-slate-900 border border-slate-700 rounded text-cyan-300 font-mono disabled:opacity-50"
                      />
                      <span className="text-[10px] text-slate-500">)</span>
                    </label>
                  </div>

                  <div className="flex items-center gap-3">
                    <input
                      type="checkbox"
                      id="chk-passive"
                      checked={enablePassiveInterfaces}
                      onChange={(e) => setEnablePassiveInterfaces(e.target.checked)}
                      className="rounded bg-slate-900 border-slate-700 text-cyan-600 focus:ring-cyan-500"
                    />
                    <label htmlFor="chk-passive" className="text-xs text-slate-300 cursor-pointer">
                      Auto-Configure Passive Interfaces on Edge LAN Ports
                    </label>
                  </div>
                </div>

                {/* Studio Action Buttons */}
                <div className="flex items-center justify-between pt-3 border-t border-slate-700/60">
                  <div className="text-xs text-slate-400">
                    {routingOpMsg && <span className="text-emerald-400 font-medium">{routingOpMsg}</span>}
                  </div>

                  <div className="flex items-center gap-2.5">
                    <button
                      onClick={handlePlanRouting}
                      disabled={loading}
                      className="px-4 py-2 text-xs font-semibold rounded-lg bg-slate-700 hover:bg-slate-600 text-slate-200 transition-colors flex items-center gap-1.5"
                    >
                      <GitBranch className="w-4 h-4 text-cyan-400" />
                      Synthesize Routing Plan
                    </button>

                    <button
                      onClick={handleApplyRouting}
                      disabled={loading}
                      className="px-4 py-2 text-xs font-semibold rounded-lg bg-cyan-700 hover:bg-cyan-600 text-white transition-colors flex items-center gap-1.5 shadow-md shadow-cyan-900/30"
                    >
                      <Play className="w-4 h-4" />
                      Apply to Packet Tracer
                    </button>

                    <button
                      onClick={handleVerifyRouting}
                      disabled={loading}
                      className="px-4 py-2 text-xs font-semibold rounded-lg bg-indigo-700 hover:bg-indigo-600 text-white transition-colors flex items-center gap-1.5 shadow-md shadow-indigo-900/30"
                    >
                      <Activity className="w-4 h-4" />
                      Inspect Live RIB & Neighbors
                    </button>
                  </div>
                </div>
              </div>

              {/* Synthesized Routing Plan Display */}
              {routingPlan && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between bg-slate-800/40 border border-slate-700/60 rounded-xl p-4">
                    <div>
                      <h4 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                        <GitBranch className="w-4 h-4 text-cyan-400" />
                        Routing Plan: {routingPlan.primary_protocol}
                      </h4>
                      <p className="text-xs text-slate-400">{routingPlan.summary_description}</p>
                    </div>
                    {routingPlan.has_backup_routing && (
                      <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-950 text-emerald-300 border border-emerald-800">
                        Redundant Backup Active
                      </span>
                    )}
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {Object.values(routingPlan.router_profiles).map((prof) => (
                      <div key={prof.device_id} className="bg-slate-800/60 border border-slate-700 rounded-xl p-4 space-y-3">
                        <div className="flex items-center justify-between border-b border-slate-700/60 pb-2">
                          <span className="font-bold text-sm text-cyan-300">{prof.device_name}</span>
                          <span className="text-[10px] px-2 py-0.5 rounded bg-slate-700 text-slate-300 font-mono">
                            {prof.device_model}
                          </span>
                        </div>

                        {/* Static Routes Table */}
                        {prof.static_routes.length > 0 && (
                          <div className="space-y-1.5">
                            <div className="text-[11px] font-semibold text-slate-300 uppercase">Static Routes</div>
                            <div className="space-y-1">
                              {prof.static_routes.map((r, i) => (
                                <div key={i} className="text-[11px] font-mono bg-slate-900/80 p-1.5 rounded flex items-center justify-between">
                                  <span className="text-slate-200">{r.destination_network}/{r.netmask}</span>
                                  <div className="flex items-center gap-1.5">
                                    <span className="text-slate-400">via {r.next_hop || r.exit_interface}</span>
                                    {r.is_floating ? (
                                      <span className="px-1 text-[9px] rounded bg-amber-950 text-amber-300 border border-amber-800">
                                        AD {r.administrative_distance}
                                      </span>
                                    ) : (
                                      <span className="px-1 text-[9px] rounded bg-slate-800 text-slate-400">
                                        AD {r.administrative_distance}
                                      </span>
                                    )}
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Dynamic Protocol Details */}
                        {prof.rip_config && (
                          <div className="space-y-1 text-xs">
                            <div className="font-semibold text-indigo-300">RIPv2 (no auto-summary)</div>
                            <div className="text-[11px] text-slate-400 font-mono">
                              Networks: {prof.rip_config.networks.join(', ')}
                            </div>
                            {prof.rip_config.passive_interfaces.length > 0 && (
                              <div className="text-[10px] text-amber-400 font-mono">
                                Passive: {prof.rip_config.passive_interfaces.join(', ')}
                              </div>
                            )}
                          </div>
                        )}

                        {prof.ospf_config && (
                          <div className="space-y-1 text-xs">
                            <div className="font-semibold text-emerald-300">OSPFv2 (Router-ID: {prof.ospf_config.router_id})</div>
                            <div className="space-y-0.5">
                              {prof.ospf_config.networks.map((on, idx) => (
                                <div key={idx} className="text-[10px] text-slate-400 font-mono">
                                  net {on.network} {on.wildcard_mask} area {on.area}
                                </div>
                              ))}
                            </div>
                            {prof.ospf_config.passive_interfaces.length > 0 && (
                              <div className="text-[10px] text-amber-400 font-mono">
                                Passive: {prof.ospf_config.passive_interfaces.join(', ')}
                              </div>
                            )}
                          </div>
                        )}

                        {prof.eigrp_config && (
                          <div className="space-y-1 text-xs">
                            <div className="font-semibold text-amber-300">EIGRP AS {prof.eigrp_config.as_number}</div>
                            <div className="text-[11px] text-slate-400 font-mono">
                              Networks: {prof.eigrp_config.networks.map((e) => e.network).join(', ')}
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Live Operational State Display */}
              {liveRoutingStates && (
                <div className="space-y-4">
                  <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-4">
                    <h4 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                      <Activity className="w-4 h-4 text-emerald-400" />
                      Live Operational Routing State Inspection (PTMP CLI)
                    </h4>
                    <p className="text-xs text-slate-400">
                      Real-time routing information base (RIB) and dynamic neighbor table extracted from Packet Tracer.
                    </p>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {liveRoutingStates.map((state) => (
                      <div key={state.device_name} className="bg-slate-800/60 border border-slate-700 rounded-xl p-4 space-y-3">
                        <div className="flex items-center justify-between border-b border-slate-700/60 pb-2">
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-sm text-slate-200">{state.device_name}</span>
                            <span className="text-[10px] px-2 py-0.5 rounded bg-slate-700 text-slate-300 font-mono">
                              {state.installed_routes.length} Routes
                            </span>
                          </div>
                          <span
                            className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                              state.is_converged
                                ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                                : 'bg-amber-950 text-amber-400 border border-amber-800'
                            }`}
                          >
                            {state.is_converged ? 'Converged' : 'Pending'}
                          </span>
                        </div>

                        {/* Installed Routes Table */}
                        <div className="space-y-1.5">
                          <div className="text-[11px] font-semibold text-slate-300 uppercase">Routing Table (RIB)</div>
                          <div className="max-h-48 overflow-y-auto space-y-1 bg-slate-950/60 p-2 rounded-lg font-mono text-[11px]">
                            {state.installed_routes.length === 0 ? (
                              <div className="text-slate-500 italic">No routes installed</div>
                            ) : (
                              state.installed_routes.map((rt, idx) => (
                                <div key={idx} className="flex items-center justify-between text-slate-300">
                                  <div className="flex items-center gap-1.5">
                                    <span className="w-6 px-1 text-[9px] rounded bg-slate-800 text-center font-bold text-cyan-400">
                                      {rt.protocol_code}
                                    </span>
                                    <span>{rt.prefix}</span>
                                  </div>
                                  <span className="text-slate-500 text-[10px]">
                                    {rt.next_hop} {rt.administrative_distance !== null ? `[${rt.administrative_distance}/${rt.metric || 0}]` : ''}
                                  </span>
                                </div>
                              ))
                            )}
                          </div>
                        </div>

                        {/* OSPF Neighbors */}
                        {state.ospf_neighbors.length > 0 && (
                          <div className="space-y-1">
                            <div className="text-[11px] font-semibold text-slate-300 uppercase">OSPF Neighbors</div>
                            <div className="space-y-1 font-mono text-[11px]">
                              {state.ospf_neighbors.map((nbr, idx) => (
                                <div key={idx} className="flex items-center justify-between bg-slate-900/60 p-1.5 rounded">
                                  <span className="text-emerald-400">{nbr.neighbor_id} ({nbr.interface})</span>
                                  <span className="text-slate-300">{nbr.state}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Discrepancies if any */}
                        {state.discrepancies.length > 0 && (
                          <div className="space-y-1 text-[11px] text-amber-300 bg-amber-950/40 border border-amber-800/60 p-2 rounded">
                            <div className="font-semibold text-amber-200">Discrepancies:</div>
                            {state.discrepancies.map((d, idx) => (
                              <div key={idx}>• {d}</div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
          {activeTab === 'plan' && plan && (
            <div className="space-y-6 max-w-5xl mx-auto">
              <div className="flex items-center justify-between bg-slate-800/40 border border-slate-700/60 rounded-xl p-4">
                <div>
                  <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                    <FileCode className="w-4 h-4 text-cyan-400" />
                    Dependency-Ordered Deployment Plan: {plan.plan_id}
                  </h3>
                  <p className="text-xs text-slate-400">
                    {plan.total_operations} atomic configuration tasks | Estimated execution time: ~{plan.estimated_duration_seconds.toFixed(0)}s
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={handleStartDeployment}
                    className="px-4 py-2 text-xs font-semibold rounded-lg bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white shadow-lg shadow-cyan-600/20 transition-all flex items-center gap-1.5"
                  >
                    <Play className="w-4 h-4" />
                    Execute Approved Plan
                  </button>
                </div>
              </div>

              {/* Intent & Design Summary */}
              {intent && design && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-4 space-y-2">
                    <div className="text-xs font-bold text-cyan-400 uppercase font-mono">Parsed Objective Intent</div>
                    <div className="text-xs text-slate-200 font-medium">{intent.primary_goal}</div>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {intent.detected_protocols.map((p) => (
                        <span key={p} className="text-[10px] px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800 font-mono">
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-4 space-y-2">
                    <div className="text-xs font-bold text-indigo-400 uppercase font-mono">Derived Network Architecture</div>
                    <div className="text-xs text-slate-300">
                      Protocol: <span className="font-semibold text-slate-100">{design.routing.protocol}</span> | Subnets: <span className="font-semibold text-slate-100">{design.subnets.length}</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {design.subnets.map((s) => (
                        <span key={s.network} className="text-[10px] px-2 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-800 font-mono">
                          {s.network}/{s.prefix_length}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* Operations List */}
              <div className="space-y-3">
                {plan.operations.map((op, idx) => (
                  <div key={op.operation_id} className="bg-slate-800/60 border border-slate-700 rounded-lg p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2.5">
                        <span className="w-6 h-6 rounded-full bg-slate-700 text-slate-300 font-mono text-xs flex items-center justify-center font-bold">
                          {idx + 1}
                        </span>
                        <span className="font-semibold text-xs text-slate-200">{op.device_name}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-indigo-950 text-indigo-300 border border-indigo-800 font-mono">
                          {op.technology}
                        </span>
                      </div>
                      <span className="text-xs text-slate-400">{op.objective_description}</span>
                    </div>

                    <div className="bg-slate-950 rounded p-2.5 font-mono text-xs text-slate-300 space-y-1">
                      {op.commands.map((cmd, cIdx) => (
                        <div key={cIdx} className="text-emerald-400">
                          <span className="text-slate-600 select-none mr-2">&gt;</span>
                          {cmd}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 3: LIVE EXECUTION */}
          {activeTab === 'live' && deploymentStatus && (
            <div className="space-y-6 max-w-5xl mx-auto">
              {/* Progress and State */}
              <div className="bg-slate-800/60 border border-slate-700/80 rounded-xl p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-xs uppercase font-mono text-slate-400">Current Execution Stage</div>
                    <div className="text-lg font-bold text-cyan-400 flex items-center gap-2">
                      <Activity className="w-5 h-5 animate-spin" />
                      {deploymentStatus.state}
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    {isAwaitingApproval && (
                      <button
                        onClick={handleApprove}
                        className="px-4 py-2 text-xs font-bold rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-600/30 animate-pulse flex items-center gap-1.5"
                      >
                        <CheckCircle2 className="w-4 h-4" />
                        Approve & Proceed
                      </button>
                    )}

                    {deploymentStatus.is_active && (
                      <button
                        onClick={handleCancel}
                        className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-rose-950 hover:bg-rose-900 text-rose-300 border border-rose-800 flex items-center gap-1.5"
                      >
                        <Pause className="w-3.5 h-3.5" />
                        Cancel
                      </button>
                    )}
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>{deploymentStatus.current_operation || 'Processing stage...'}</span>
                    <span>{deploymentStatus.progress_percent.toFixed(0)}%</span>
                  </div>
                  <div className="w-full bg-slate-950 h-2.5 rounded-full overflow-hidden border border-slate-700">
                    <div
                      className="bg-gradient-to-r from-cyan-500 to-indigo-500 h-full transition-all duration-300"
                      style={{ width: `${deploymentStatus.progress_percent}%` }}
                    />
                  </div>
                </div>

                {/* Health Metric Cards */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-2">
                  <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-3 text-center">
                    <div className="text-[10px] text-slate-400 uppercase font-mono">Devices Instantiated</div>
                    <div className="text-xl font-bold text-slate-100">{deploymentStatus.device_count}</div>
                  </div>
                  <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-3 text-center">
                    <div className="text-[10px] text-slate-400 uppercase font-mono">Links Connected</div>
                    <div className="text-xl font-bold text-slate-100">{deploymentStatus.link_count}</div>
                  </div>
                  <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-3 text-center">
                    <div className="text-[10px] text-slate-400 uppercase font-mono">Verified Tasks</div>
                    <div className="text-xl font-bold text-slate-100">{deploymentStatus.verified_count}</div>
                  </div>
                  <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-3 text-center">
                    <div className="text-[10px] text-slate-400 uppercase font-mono">Connectivity Pass Rate</div>
                    <div className="text-xl font-bold text-emerald-400">
                      {deploymentStatus.connectivity_pass_rate.toFixed(1)}%
                    </div>
                  </div>
                </div>
              </div>

              {/* Streaming Execution Terminal Logs */}
              <div className="bg-slate-950 border border-slate-800 rounded-xl overflow-hidden shadow-2xl">
                <div className="flex items-center justify-between px-4 py-2.5 bg-slate-900 border-b border-slate-800 text-xs">
                  <div className="flex items-center gap-2 font-mono text-slate-300">
                    <Terminal className="w-4 h-4 text-emerald-400" />
                    <span>PTMP Terminal Line Stream & Stage Logs</span>
                  </div>
                  <span className="text-[10px] text-slate-500 font-mono">{deploymentStatus.logs.length} entries</span>
                </div>

                <div className="p-4 font-mono text-xs text-slate-300 max-h-80 overflow-y-auto space-y-1">
                  {deploymentStatus.logs.map((log, idx) => (
                    <div key={idx} className="leading-relaxed">
                      {log.includes('FATAL') ? (
                        <span className="text-rose-400">{log}</span>
                      ) : log.includes('SUCCESS') || log.includes('Saved') ? (
                        <span className="text-emerald-400">{log}</span>
                      ) : log.includes('WARNING') ? (
                        <span className="text-amber-400">{log}</span>
                      ) : (
                        log
                      )}
                    </div>
                  ))}
                  <div ref={logsEndRef} />
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: DIAGNOSTICS & REPAIRS */}
          {activeTab === 'diagnostics' && (
            <div className="space-y-6 max-w-5xl mx-auto">
              <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-5">
                <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                  <Zap className="w-4 h-4 text-amber-400" />
                  Autonomous Fault Diagnosis & Self-Healing Engine
                </h3>
                <p className="text-xs text-slate-400 mt-1">
                  Distinguishes verified factual root causes from network hypotheses and executes bounded, non-destructive remediation.
                </p>
              </div>

              {/* Diagnostic Findings */}
              {report?.diagnostic_findings && report.diagnostic_findings.length > 0 ? (
                <div className="space-y-3">
                  {report.diagnostic_findings.map((f) => (
                    <div key={f.finding_id} className="bg-slate-800/60 border border-slate-700 rounded-lg p-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                              f.is_confirmed
                                ? 'bg-rose-950 text-rose-300 border border-rose-800'
                                : 'bg-amber-950 text-amber-300 border border-amber-800'
                            }`}
                          >
                            {f.is_confirmed ? 'CONFIRMED ROOT CAUSE' : 'HYPOTHESIS'}
                          </span>
                          <span className="font-semibold text-xs text-slate-200">{f.target_device}</span>
                        </div>
                        <span className="text-xs text-slate-400">Confidence: {f.confidence_percent}%</span>
                      </div>
                      <div className="text-xs text-slate-300 font-medium">{f.symptom}</div>
                      <div className="text-xs text-slate-400">Evidence: {f.evidence}</div>
                      <div className="text-xs text-emerald-400 bg-emerald-950/40 p-2 rounded border border-emerald-900/60">
                        Suggested Correction: {f.suggested_correction}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-10 bg-slate-800/20 border border-dashed border-slate-700 rounded-xl text-slate-400 text-xs">
                  <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto mb-2 opacity-80" />
                  No unresolved faults detected. Network converged successfully!
                </div>
              )}
            </div>
          )}

          {/* TAB 5: FINAL REPORT & SAVE */}
          {activeTab === 'report' && (
            <div className="space-y-6 max-w-5xl mx-auto">
              {/* Manual Save Card */}
              <div className="bg-slate-800/60 border border-slate-700/80 rounded-xl p-5 flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                    <Save className="w-4 h-4 text-cyan-400" />
                    Cisco Packet Tracer Native Project Save (.pkt)
                  </h3>
                  <p className="text-xs text-slate-400 mt-1">
                    Directly saves canvas via official PTMP IPC <code className="text-slate-300">appWindow.fileSaveAs</code> with authorized FILE privileges.
                  </p>
                  {manualSaveMsg && <p className="text-xs text-emerald-400 mt-2">{manualSaveMsg}</p>}
                </div>

                <button
                  onClick={handleSavePkt}
                  disabled={loading}
                  className="px-4 py-2.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-600/20 transition-all flex items-center gap-2"
                >
                  <Save className="w-4 h-4" />
                  Save .pkt Project
                </button>
              </div>

              {/* Comprehensive Audit Summary */}
              {report && (
                <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-5 space-y-4">
                  <div className="flex items-center justify-between border-b border-slate-700/60 pb-3">
                    <div>
                      <h3 className="text-sm font-bold text-slate-200">Deployment Audit Summary: {report.deployment_id}</h3>
                      <p className="text-xs text-slate-400">Total Duration: {report.total_duration_seconds.toFixed(1)}s</p>
                    </div>
                    <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-950 text-emerald-300 border border-emerald-800">
                      {report.final_state}
                    </span>
                  </div>

                  <div className="text-xs text-slate-300 leading-relaxed bg-slate-900/60 p-3 rounded-lg border border-slate-800">
                    {report.executive_summary}
                  </div>

                  <div className="space-y-2">
                    <div className="text-xs font-bold text-slate-300">Objectives Achieved:</div>
                    <ul className="space-y-1">
                      {report.objectives_achieved.map((obj, i) => (
                        <li key={i} className="text-xs text-emerald-400 flex items-center gap-2">
                          <CheckCircle2 className="w-3.5 h-3.5 flex-shrink-0" />
                          <span>{obj}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="flex items-center justify-between px-6 py-4 border-t border-slate-800 bg-slate-950/60">
          <div className="text-xs text-slate-500 flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-slate-400" />
            <span>Autonomous Engine active • Packet Tracer 9.0 PTMP Bridge port 39000</span>
          </div>

          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-medium rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
