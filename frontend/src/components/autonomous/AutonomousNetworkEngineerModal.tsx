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
    title: 'Static Routing with Default Gateways',
    prompt:
      'Deploy deterministic static routing with default gateway paths across all core and edge devices. Verify 100% end-to-end ping connectivity.',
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
  const [activeTab, setActiveTab] = useState<'studio' | 'plan' | 'live' | 'diagnostics' | 'report'>('studio');
  const [objectiveText, setObjectiveText] = useState(
    'Configure deterministic static routing and default gateway paths across all devices. Verify 100% end-to-end reachability.'
  );
  const [autonomyMode, setAutonomyMode] = useState<AutonomyMode>('APPROVAL_REQUIRED');
  const [autoSaveProject, setAutoSaveProject] = useState(true);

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

          {/* TAB 2: PLAN */}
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
