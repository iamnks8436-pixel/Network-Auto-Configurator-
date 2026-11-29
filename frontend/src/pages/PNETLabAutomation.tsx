import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { ReactFlow, Background, Controls, type Node, type Edge } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  ExternalLink,
  FileText,
  KeyRound,
  Network,
  Play,
  RefreshCw,
  Server,
  ShieldAlert,
  Upload,
  Wrench,
} from 'lucide-react';
import {
  pnetlabApi,
  type PNETLabAutonomousRun,
  type PNETLabCaptchaHandoff,
  type PNETLabReadinessReport,
  type TopologyInterpretationResult,
} from '../api/pnetlab';

export const PNETLabAutomation: React.FC = () => {
  const [readiness, setReadiness] = useState<PNETLabReadinessReport | null>(null);
  const [checkingSession, setCheckingSession] = useState(false);
  const [handoff, setHandoff] = useState<PNETLabCaptchaHandoff | null>(null);
  const [showManualFallback, setShowManualFallback] = useState(false);
  const [cookieInput, setCookieInput] = useState('');

  const [labName, setLabName] = useState('NAC_Auto_Lab');
  const [objectiveText, setObjectiveText] = useState('Configure interface IPs and OSPF area 0');
  const [textInput, setTextInput] = useState(
    'R1 Gi0/0 10.0.12.1/30\nR2 Gi0/0 10.0.12.2/30\nR1 Gi0/0 <-> R2 Gi0/0\nConfigure OSPF area 0.'
  );
  const [interpretation, setInterpretation] = useState<TopologyInterpretationResult | null>(null);
  const [activeRun, setActiveRun] = useState<PNETLabAutonomousRun | null>(null);
  const [runHistory, setRunHistory] = useState<PNETLabAutonomousRun[]>([]);
  const [clarifyAnswers, setClarifyAnswers] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const refreshStatus = useCallback(async () => {
    setCheckingSession(true);
    try {
      const [r, runs] = await Promise.all([pnetlabApi.getReadiness(), pnetlabApi.listRuns()]);
      setReadiness(r);
      setRunHistory(runs);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to query PNETLab status');
    } finally {
      setCheckingSession(false);
    }
  }, []);

  useEffect(() => {
    refreshStatus();
    const isDeploying =
      activeRun &&
      ['provisioning_lab', 'deploying_configurations', 'validating_network', 'troubleshooting_and_recovery'].includes(
        activeRun.stage
      );
    const intervalMs = isDeploying ? 2000 : 10000;
    const timer = setInterval(async () => {
      await refreshStatus();
      if (activeRun) {
        try {
          const latest = await pnetlabApi.getRun(activeRun.run_id);
          setActiveRun(latest);
        } catch {
          // ignore transient poll error
        }
      }
    }, intervalMs);
    const onMsg = (ev: MessageEvent) => {
      if (ev.data === 'pnetlab-authenticated') {
        setHandoff(null);
        refreshStatus();
      }
    };
    window.addEventListener('message', onMsg);
    return () => {
      clearInterval(timer);
      window.removeEventListener('message', onMsg);
    };
  }, [refreshStatus, activeRun]);

  const handleInterpretText = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await pnetlabApi.interpretText(textInput, labName);
      setInterpretation(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Interpretation failed');
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await pnetlabApi.interpretUpload(file, labName);
      setInterpretation(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setLoading(false);
    }
  };

  const handleStartRun = async () => {
    if (!interpretation) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const run = await pnetlabApi.startRun({
        topology: interpretation.topology,
        lab_name: labName,
        objective_text: objectiveText,
        require_approval: true,
      });
      setActiveRun(run);
      await refreshStatus();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to start run');
    } finally {
      setLoading(false);
    }
  };

  const handleClarify = async () => {
    if (!activeRun) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const run = await pnetlabApi.clarifyRun(activeRun.run_id, clarifyAnswers);
      setActiveRun(run);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Clarification failed');
    } finally {
      setLoading(false);
    }
  };

  const flowData = useMemo(() => {
    const topo = activeRun?.topology ?? interpretation?.topology;
    if (!topo) return { nodes: [] as Node[], edges: [] as Edge[] };
    const nodes: Node[] = topo.devices.map((d, idx) => ({
      id: d.id,
      position: {
        x: d.position?.x && d.position.x > 0 ? d.position.x : 60 + (idx % 4) * 160,
        y: d.position?.y && d.position.y > 0 ? d.position.y : 40 + Math.floor(idx / 4) * 100,
      },
      data: { label: `${d.id}\n(${d.device_role})` },
      style: {
        background: '#16161f',
        color: '#e4e4e7',
        border: '1px solid #34d399',
        borderRadius: 8,
        fontSize: 11,
        padding: 6,
        whiteSpace: 'pre-line',
        textAlign: 'center',
      },
    }));
    const edges: Edge[] = topo.connections.map((c) => ({
      id: c.id,
      source: c.source_device_id,
      target: c.destination_device_id,
      label: `${c.source_interface ?? ''} ↔ ${c.destination_interface ?? ''}`.trim(),
      style: { stroke: '#22d3ee' },
      labelStyle: { fill: '#a1a1aa', fontSize: 10 },
    }));
    return { nodes, edges };
  }, [activeRun, interpretation]);

  const handleApproveAndDeploy = async () => {
    if (!activeRun) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const run = await pnetlabApi.approveRun(activeRun.run_id, true);
      setActiveRun(run);
      await refreshStatus();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Execution failed');
    } finally {
      setLoading(false);
    }
  };

  const handleSignInPopup = () => {
    setErrorMsg(null);
    const popup = window.open(
      '/api/pnetlab/auth/portal/login',
      'pnetlab_login',
      'width=440,height=600'
    );
    const pollTimer = setInterval(async () => {
      try {
        const r = await pnetlabApi.getReadiness();
        setReadiness(r);
        if (r.is_authenticated || (popup && popup.closed)) {
          clearInterval(pollTimer);
          if (r.is_authenticated) {
            setHandoff(null);
          }
        }
      } catch {
        clearInterval(pollTimer);
      }
    }, 2000);
  };

  const handleInitiateCaptcha = async () => {
    handleSignInPopup();
    try {
      const h = await pnetlabApi.initiateCaptcha();
      setHandoff(h);
    } catch {
      // Popup flow already opened
    }
  };

  const handleCompleteCaptcha = async () => {
    if (!cookieInput.trim()) return;
    setErrorMsg(null);
    try {
      await pnetlabApi.completeCaptcha(cookieInput.trim());
      setCookieInput('');
      setHandoff(null);
      await refreshStatus();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Session validation failed');
    }
  };

  const displayAuthLabel = checkingSession && !readiness
    ? 'Checking session'
    : readiness?.state === 'authenticated'
      ? 'Authenticated'
      : readiness?.state === 'session expired'
        ? 'Session expired'
        : readiness?.state === 'VM unreachable'
          ? 'PNETLab unreachable'
          : readiness?.state === 'authentication required'
            ? 'Authentication required'
            : (readiness?.state ?? 'Checking session');

  const stateColor =
    readiness?.state === 'authenticated'
      ? 'text-emerald-400 border-emerald-500/30 bg-emerald-500/10'
      : readiness?.state === 'session expired'
        ? 'text-amber-300 border-amber-500/40 bg-amber-500/15'
        : readiness?.is_ready
          ? 'text-amber-400 border-amber-500/30 bg-amber-500/10'
          : 'text-rose-400 border-rose-500/30 bg-rose-500/10';

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      {/* PNETLab VM Readiness & Authentication Bar */}
      <div className="bg-[#101015] border border-[#22222b] rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Server className="w-5 h-5 text-cyan-400" />
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-zinc-100">
                PNETLab Target ({readiness?.host ?? '192.168.113.128'}:{readiness?.port ?? 80})
              </span>
              <span className={`text-xs px-2 py-0.5 rounded border font-mono ${stateColor}`}>
                {displayAuthLabel}
              </span>
            </div>
            <p className="text-xs text-zinc-400 mt-0.5">{readiness?.message}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={refreshStatus}
            className="px-3 py-1.5 rounded-lg bg-[#181820] hover:bg-[#22222c] border border-[#2a2a35] text-xs text-zinc-200 flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          {readiness?.is_ready && !readiness?.is_authenticated && (
            <button
              onClick={handleInitiateCaptcha}
              className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-xs text-amber-300 flex items-center gap-1.5"
            >
              <KeyRound className="w-3.5 h-3.5" /> Sign in to PNETLab
            </button>
          )}
        </div>
      </div>

      {/* CAPTCHA Handoff Panel */}
      {handoff && (
        <div className="bg-[#13131a] border border-amber-500/30 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-amber-300 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4" /> Complete PNETLab Sign-In in the Popup Window
            </h3>
            <div className="flex items-center gap-3">
              <button
                onClick={handleSignInPopup}
                className="text-xs text-cyan-400 hover:underline flex items-center gap-1"
              >
                Re-open Login Popup <ExternalLink className="w-3 h-3" />
              </button>
              <button
                onClick={() => setShowManualFallback(!showManualFallback)}
                className="text-[11px] text-zinc-400 hover:text-zinc-200 underline"
              >
                {showManualFallback ? 'Hide Manual Fallback' : 'Manual Fallback'}
              </button>
            </div>
          </div>
          <p className="text-xs text-zinc-300">
            Log in and solve the CAPTCHA in the PNETLab popup window. NAC will automatically capture, encrypt, and persist your session—no DevTools or cookie copying required.
          </p>
          {showManualFallback && (
            <div className="flex gap-2 pt-1">
              <input
                type="password"
                value={cookieInput}
                onChange={(e) => setCookieInput(e.target.value)}
                placeholder="Optional fallback: paste token=...; _session=...; XSRF-TOKEN=..."
                className="flex-1 bg-[#0a0a0e] border border-[#262630] rounded-lg px-3 py-1.5 text-xs text-zinc-100"
              />
              <button
                onClick={handleCompleteCaptcha}
                className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
              >
                Validate Session
              </button>
            </div>
          )}
        </div>
      )}

      {errorMsg && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs rounded-lg p-3">
          {errorMsg}
        </div>
      )}

      {/* Main 2-Column Workspace: Input & Plan / Execution & Validation */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Topology Input & Extracted Preview */}
        <div className="bg-[#101015] border border-[#22222b] rounded-xl p-5 space-y-4">
          <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
            <FileText className="w-4 h-4 text-emerald-400" /> A. Topology Input & Understanding
          </h2>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Target Lab Name</label>
              <input
                value={labName}
                onChange={(e) => setLabName(e.target.value)}
                className="w-full bg-[#0a0a0e] border border-[#262630] rounded-lg px-3 py-1.5 text-xs text-zinc-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Upload Diagram (.drawio, .png, .jpg, .pdf)</label>
              <label className="flex items-center justify-center gap-2 px-3 py-1.5 rounded-lg bg-[#181820] hover:bg-[#22222c] border border-[#2a2a35] text-xs text-zinc-200 cursor-pointer">
                <Upload className="w-3.5 h-3.5" /> Choose File
                <input type="file" accept=".drawio,.xml,.png,.jpg,.jpeg,.pdf" onChange={handleFileUpload} className="hidden" />
              </label>
            </div>
          </div>

          <div>
            <label className="block text-[11px] text-zinc-400 mb-1">Written Topology & Requirements</label>
            <textarea
              rows={4}
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              className="w-full bg-[#0a0a0e] border border-[#262630] rounded-lg p-3 text-xs font-mono text-zinc-200"
            />
          </div>

          <div>
            <label className="block text-[11px] text-zinc-400 mb-1">Design Objective</label>
            <input
              value={objectiveText}
              onChange={(e) => setObjectiveText(e.target.value)}
              className="w-full bg-[#0a0a0e] border border-[#262630] rounded-lg px-3 py-1.5 text-xs text-zinc-100"
            />
          </div>

          <div className="flex gap-2">
            <button
              onClick={handleInterpretText}
              disabled={loading}
              className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-xs font-medium text-white flex items-center gap-1.5"
            >
              <Network className="w-3.5 h-3.5" /> Interpret Topology
            </button>
            {interpretation && (
              <button
                onClick={handleStartRun}
                disabled={loading}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" /> Generate Deployment Plan
              </button>
            )}
          </div>

          {interpretation && (
            <div className="bg-[#0b0b0f] border border-[#202028] rounded-lg p-3 space-y-2">
              <div className="flex justify-between text-xs">
                <span className="text-zinc-300 font-medium">{interpretation.summary}</span>
                <span className="text-emerald-400 font-mono">Conf: {Math.round(interpretation.confidence * 100)}%</span>
              </div>
              <div className="text-[11px] text-zinc-400 font-mono">
                Devices: {interpretation.topology.devices.map((d) => `${d.id} (${d.device_role})`).join(', ')}
              </div>
            </div>
          )}

          {flowData.nodes.length > 0 && (
            <div className="h-56 w-full rounded-lg border border-[#202028] bg-[#08080b] overflow-hidden">
              <ReactFlow nodes={flowData.nodes} edges={flowData.edges} fitView proOptions={{ hideAttribution: true }}>
                <Background color="#1e1e28" gap={16} />
                <Controls />
              </ReactFlow>
            </div>
          )}
        </div>

        {/* Right: Planner, Approval, Execution & Validation Matrix */}
        <div className="bg-[#101015] border border-[#22222b] rounded-xl p-5 space-y-4">
          <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
            <Activity className="w-4 h-4 text-cyan-400" /> B. Deployment Plan, Execution & Validation
          </h2>

          {!activeRun ? (
            <p className="text-xs text-zinc-500">
              Interpret a topology and click "Generate Deployment Plan" to inspect templates, CPU/RAM requirements, and deploy to PNETLab.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between bg-[#0b0b0f] border border-[#202028] rounded-lg p-3">
                <div>
                  <span className="text-[10px] font-mono text-zinc-500 uppercase">Run {activeRun.run_id}</span>
                  <div className="text-xs font-semibold text-zinc-100 mt-0.5">Stage: {activeRun.stage}</div>
                </div>
                {activeRun.stage === 'awaiting_approval' && (
                  <button
                    onClick={handleApproveAndDeploy}
                    disabled={loading}
                    className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                  >
                    Approve & Deploy to PNETLab
                  </button>
                )}
                {activeRun.stage === 'paused_network_issue' && (
                  <button
                    onClick={handleApproveAndDeploy}
                    disabled={loading}
                    className="px-4 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-xs font-medium text-white"
                  >
                    Resume from Checkpoint
                  </button>
                )}
                {activeRun.stage === 'paused_network_issue' && (
                <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-lg p-3 text-xs text-cyan-200">
                  Network interruption detected—progress saved ({Object.keys(activeRun.node_id_map).length} nodes,{' '}
                  {activeRun.links_created?.length ?? 0} links, {activeRun.configured_devices?.length ?? 0} configured). Click Resume from Checkpoint when reachable.
                </div>
              )}

              {activeRun.stage === 'awaiting_authentication' && (
                  <button
                    onClick={readiness?.is_authenticated ? handleApproveAndDeploy : handleInitiateCaptcha}
                    disabled={loading}
                    className="px-4 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
                  >
                    {readiness?.is_authenticated ? 'Resume Deployment' : 'Authenticate to Resume'}
                  </button>
                )}
              </div>

              {activeRun.stage === 'paused_network_issue' && (
                <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-lg p-3 text-xs text-cyan-200">
                  Network interruption detected—progress saved ({Object.keys(activeRun.node_id_map).length} nodes,{' '}
                  {activeRun.links_created?.length ?? 0} links, {activeRun.configured_devices?.length ?? 0} configured). Click Resume from Checkpoint when reachable.
                </div>
              )}

              {activeRun.stage === 'awaiting_authentication' && (
                <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 text-xs text-amber-200">
                  Deployment paused: PNETLab session is not authenticated or has expired. Complete CAPTCHA login above, then click Resume Deployment.
                </div>
              )}

              {/* Clarification Checkpoint */}
              {activeRun.stage === 'awaiting_clarification' && (
                <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 space-y-2">
                  <div className="text-xs font-semibold text-amber-300 flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4" /> Clarification Required
                  </div>
                  {activeRun.ambiguities.map((amb) => (
                    <div key={amb.id} className="space-y-1">
                      <p className="text-xs text-zinc-200">{amb.question}</p>
                      <input
                        placeholder={`Proposed: ${amb.proposed_interpretation}`}
                        value={clarifyAnswers[amb.id] ?? ''}
                        onChange={(e) => setClarifyAnswers({ ...clarifyAnswers, [amb.id]: e.target.value })}
                        className="w-full bg-[#0a0a0e] border border-[#262630] rounded px-2.5 py-1 text-xs text-zinc-100"
                      />
                    </div>
                  ))}
                  <button
                    onClick={handleClarify}
                    className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-xs text-white"
                  >
                    Submit Clarification & Continue
                  </button>
                </div>
              )}

              {/* Plan Summary */}
              {activeRun.plan_summary && (
                <div className="grid grid-cols-3 gap-2 text-xs bg-[#0b0b0f] border border-[#202028] rounded-lg p-3">
                  <div className="flex items-center gap-1.5 text-zinc-300">
                    <Server className="w-3.5 h-3.5 text-cyan-400" />
                    {activeRun.plan_summary.device_count} Nodes / {activeRun.plan_summary.link_count} Links
                  </div>
                  <div className="flex items-center gap-1.5 text-zinc-300">
                    <Cpu className="w-3.5 h-3.5 text-emerald-400" />
                    {activeRun.plan_summary.total_cpu} vCPU / {activeRun.plan_summary.total_ram_mb} MB RAM
                  </div>
                  <div className="text-zinc-400 font-mono truncate">
                    Templates: {Object.values(activeRun.plan_summary.template_assignments).join(', ')}
                  </div>
                </div>
              )}

              {/* Validation Matrix */}
              {activeRun.validation_matrix.length > 0 && (
                <div className="space-y-1.5">
                  <h3 className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> Network Validation Matrix
                  </h3>
                  <div className="overflow-x-auto border border-[#202028] rounded-lg">
                    <table className="w-full text-left text-[11px]">
                      <thead className="bg-[#14141b] text-zinc-400 font-mono">
                        <tr>
                          <th className="p-2">Device</th>
                          <th className="p-2">Target</th>
                          <th className="p-2">Actual</th>
                          <th className="p-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1e1e26]">
                        {activeRun.validation_matrix.map((row, i) => (
                          <tr key={i} className="text-zinc-200">
                            <td className="p-2 font-mono">{row.device}</td>
                            <td className="p-2">{row.target}</td>
                            <td className="p-2">{row.actual}</td>
                            <td className={`p-2 font-mono font-bold ${row.status === 'PASS' ? 'text-emerald-400' : 'text-rose-400'}`}>
                              {row.status}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Recovery Audit */}
              {activeRun.recovery_audit.length > 0 && (
                <div className="text-xs bg-[#0b0b0f] border border-[#202028] rounded-lg p-3 space-y-1">
                  <div className="font-semibold text-amber-300 flex items-center gap-1.5">
                    <Wrench className="w-3.5 h-3.5" /> Self-Recovery Audit Trail
                  </div>
                  {activeRun.recovery_audit.map((r, i) => (
                    <div key={i} className="text-[11px] text-zinc-300 font-mono">
                      [Attempt {r.attempt}] {r.device}: {r.issue} → {r.action_taken} ({r.outcome})
                    </div>
                  ))}
                </div>
              )}

              {/* Logs */}
              <div className="bg-[#08080b] border border-[#1d1d24] rounded-lg p-2.5 max-h-36 overflow-y-auto font-mono text-[11px] text-zinc-400 space-y-0.5">
                {activeRun.logs.map((l, idx) => (
                  <div key={idx}>{l}</div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Deployment History */}
      {runHistory.length > 0 && (
        <div className="bg-[#101015] border border-[#22222b] rounded-xl p-4 space-y-2">
          <h3 className="text-xs font-semibold text-zinc-300 uppercase tracking-wider font-mono">
            Deployment History ({runHistory.length})
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {runHistory.map((r) => (
              <button
                key={r.run_id}
                onClick={() => setActiveRun(r)}
                className="text-left p-2.5 rounded-lg bg-[#0b0b0f] hover:bg-[#15151d] border border-[#202028] text-xs"
              >
                <div className="font-semibold text-zinc-200">{r.lab_name}</div>
                <div className="text-[11px] font-mono text-zinc-400">
                  {r.run_id} • {r.stage}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

