/**
 * API client for Advanced Cisco Routing Protocol Automation Engine.
 */
import type {
  RoutingProtocolType,
  RoutingTopologyPlan,
  RoutingOperationalState,
} from '../types/routing';

const API_BASE = '/api/routing';

export interface RoutingPlanParams {
  project_id: string;
  protocol?: RoutingProtocolType;
  enable_floating_backup?: boolean;
  floating_distance?: number;
  enable_passive_interfaces?: boolean;
}

export interface RoutingVerifyParams {
  project_id: string;
  protocol?: RoutingProtocolType;
}

export interface RoutingApplyParams {
  project_id: string;
  protocol?: RoutingProtocolType;
  enable_floating_backup?: boolean;
  floating_distance?: number;
}

export async function planRouting(params: RoutingPlanParams): Promise<RoutingTopologyPlan> {
  const res = await fetch(`${API_BASE}/plan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_id: params.project_id,
      protocol: params.protocol || 'STATIC',
      enable_floating_backup: params.enable_floating_backup ?? true,
      floating_distance: params.floating_distance ?? 200,
      enable_passive_interfaces: params.enable_passive_interfaces ?? true,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to generate routing plan (${res.status})`);
  }
  return res.json();
}

export async function verifyLiveRouting(params: RoutingVerifyParams): Promise<RoutingOperationalState[]> {
  const res = await fetch(`${API_BASE}/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_id: params.project_id,
      protocol: params.protocol,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to verify live routing state (${res.status})`);
  }
  return res.json();
}

export async function applyRoutingPlan(params: RoutingApplyParams): Promise<{
  status: string;
  protocol: string;
  operations_applied: number;
  total_operations: number;
  errors: string[];
}> {
  const res = await fetch(`${API_BASE}/apply`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_id: params.project_id,
      protocol: params.protocol || 'STATIC',
      enable_floating_backup: params.enable_floating_backup ?? true,
      floating_distance: params.floating_distance ?? 200,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to apply routing configuration (${res.status})`);
  }
  return res.json();
}

