import { apiFetch } from './client';
import type { UNTMTopology } from '../types/untm';

export interface PNETLabReadinessReport {
  state:
    | 'VM unreachable'
    | 'server starting'
    | 'server ready'
    | 'checking session'
    | 'session expired'
    | 'authentication required'
    | 'authenticated';
  is_ready: boolean;
  is_authenticated: boolean;
  host: string;
  port: number;
  tcp_reachable: boolean;
  http_reachable: boolean;
  http_status_code?: number | null;
  message: string;
  latency_ms?: number | null;
  timestamp: string;
}

export interface PNETLabCaptchaHandoff {
  login_url: string;
  username?: string | null;
  message: string;
  status: string;
  instructions: string[];
}

export interface PNETLabLabSummary {
  id?: string | null;
  name: string;
  path: string;
  description?: string | null;
  node_count: number;
  running_nodes: number;
}

export interface TopologyAmbiguity {
  id: string;
  category: string;
  severity: string;
  description: string;
  question: string;
  proposed_interpretation: string;
  affected_items: string[];
  resolved: boolean;
  user_answer?: string | null;
}

export interface TopologyInterpretationResult {
  topology: UNTMTopology;
  ambiguities: TopologyAmbiguity[];
  needs_clarification: boolean;
  confidence: number;
  source_format: string;
  extracted_requirements: Record<string, unknown>;
  summary: string;
}

export interface ValidationMatrixRow {
  category: string;
  device: string;
  target: string;
  expected: string;
  actual: string;
  status: 'PASS' | 'FAIL';
}

export interface RecoveryAuditEntry {
  attempt: number;
  device: string;
  issue: string;
  action_taken: string;
  outcome: string;
  timestamp: string;
}

export interface PNETLabDeploymentPlanSummary {
  lab_name: string;
  lab_folder: string;
  device_count: number;
  link_count: number;
  total_cpu: number;
  total_ram_mb: number;
  template_assignments: Record<string, string>;
  missing_templates: string[];
  ip_plan_summary: Array<{ device: string; interface: string; ip: string }>;
  routing_protocols: string[];
  command_counts: Record<string, number>;
}

export interface PNETLabAutonomousRun {
  run_id: string;
  stage: string;
  is_active: boolean;
  lab_name: string;
  lab_folder: string;
  topology?: UNTMTopology | null;
  ambiguities: TopologyAmbiguity[];
  missing_resources: string[];
  plan_summary?: PNETLabDeploymentPlanSummary | null;
  node_id_map: Record<string, string>;
  lab_created?: boolean;
  links_created?: string[];
  nodes_started?: boolean;
  configured_devices?: string[];
  validation_matrix: ValidationMatrixRow[];
  recovery_audit: RecoveryAuditEntry[];
  logs: string[];
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export const pnetlabApi = {
  getReadiness: () => apiFetch<PNETLabReadinessReport>('/api/pnetlab/readiness'),
  initiateCaptcha: () => apiFetch<PNETLabCaptchaHandoff>('/api/pnetlab/auth/captcha/initiate', { method: 'POST' }),
  completeCaptcha: (raw_cookie_string: string) =>
    apiFetch('/api/pnetlab/auth/captcha/complete', {
      method: 'POST',
      body: JSON.stringify({ raw_cookie_string }),
    }),
  listLabs: (folder = '/') =>
    apiFetch<{ folders: Array<{ name: string; path: string }>; labs: PNETLabLabSummary[] }>(
      `/api/pnetlab/labs?folder=${encodeURIComponent(folder)}`
    ),
  interpretText: (text: string, name = 'Text-Derived Topology') =>
    apiFetch<TopologyInterpretationResult>('/api/pnetlab/automation/interpret/text', {
      method: 'POST',
      body: JSON.stringify({ text, name }),
    }),
  interpretUpload: async (file: File, name = 'Uploaded Topology'): Promise<TopologyInterpretationResult> => {
    const form = new FormData();
    form.append('file', file);
    form.append('name', name);
    const resp = await fetch('/api/pnetlab/automation/interpret/upload', {
      method: 'POST',
      body: form,
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      throw new Error(err.detail || 'Upload interpretation failed');
    }
    return resp.json();
  },
  startRun: (payload: {
    topology: UNTMTopology;
    lab_name: string;
    lab_folder?: string;
    objective_text?: string;
    require_approval?: boolean;
  }) =>
    apiFetch<PNETLabAutonomousRun>('/api/pnetlab/automation/runs/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  clarifyRun: (runId: string, answers: Record<string, string>) =>
    apiFetch<PNETLabAutonomousRun>(`/api/pnetlab/automation/runs/${runId}/clarify`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    }),
  approveRun: (runId: string, background = true) =>
    apiFetch<PNETLabAutonomousRun>(`/api/pnetlab/automation/runs/${runId}/approve?background=${background}`, {
      method: 'POST',
    }),
  getRun: (runId: string) => apiFetch<PNETLabAutonomousRun>(`/api/pnetlab/automation/runs/${runId}`),
  listRuns: () => apiFetch<PNETLabAutonomousRun[]>('/api/pnetlab/automation/runs'),
};
