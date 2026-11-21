import { apiFetch } from './client';
import type {
  NetworkObjectiveRequest,
  InterpretedIntent,
  CapabilityAuditReport,
  NetworkDesign,
  DeploymentPlan,
  AutonomousDeploymentStatus,
  AutonomousDeploymentReport,
} from '../types/autonomous';

export async function interpretObjective(req: NetworkObjectiveRequest): Promise<InterpretedIntent> {
  return apiFetch<InterpretedIntent>('/api/autonomous/interpret', {
    method: 'POST',
    body: JSON.stringify(req),
  });
}

export async function auditCapabilities(projectId: string): Promise<CapabilityAuditReport> {
  return apiFetch<CapabilityAuditReport>(`/api/autonomous/capabilities/${projectId}`);
}

export async function generateDesign(req: NetworkObjectiveRequest): Promise<NetworkDesign> {
  return apiFetch<NetworkDesign>('/api/autonomous/design', {
    method: 'POST',
    body: JSON.stringify(req),
  });
}

export async function generatePlan(req: NetworkObjectiveRequest): Promise<DeploymentPlan> {
  return apiFetch<DeploymentPlan>('/api/autonomous/plan', {
    method: 'POST',
    body: JSON.stringify(req),
  });
}

export async function startDeployment(req: NetworkObjectiveRequest): Promise<AutonomousDeploymentStatus> {
  return apiFetch<AutonomousDeploymentStatus>('/api/autonomous/deploy', {
    method: 'POST',
    body: JSON.stringify(req),
  });
}

export async function getDeploymentStatus(deploymentId: string): Promise<AutonomousDeploymentStatus> {
  return apiFetch<AutonomousDeploymentStatus>(`/api/autonomous/status/${deploymentId}`);
}

export async function getDeploymentLogs(deploymentId: string): Promise<string[]> {
  return apiFetch<string[]>(`/api/autonomous/logs/${deploymentId}`);
}

export async function approveDeployment(deploymentId: string): Promise<{ status: string; deployment_id: string }> {
  return apiFetch<{ status: string; deployment_id: string }>(`/api/autonomous/approve/${deploymentId}`, {
    method: 'POST',
  });
}

export async function cancelDeployment(deploymentId: string): Promise<{ status: string; deployment_id: string }> {
  return apiFetch<{ status: string; deployment_id: string }>(`/api/autonomous/cancel/${deploymentId}`, {
    method: 'POST',
  });
}

export async function getDeploymentReport(deploymentId: string): Promise<AutonomousDeploymentReport> {
  return apiFetch<AutonomousDeploymentReport>(`/api/autonomous/report/${deploymentId}`);
}

export async function savePacketTracerProject(projectId: string): Promise<{
  status: string;
  project_id: string;
  file_path: string;
  file_size_bytes: number;
}> {
  return apiFetch<{
    status: string;
    project_id: string;
    file_path: string;
    file_size_bytes: number;
  }>(`/api/autonomous/save-project/${projectId}`, {
    method: 'POST',
  });
}
