/**
 * API client for Cisco Packet Tracer 9.0.0 Bridge
 */
import { apiFetch } from './client';
import type {
  PacketTracerStatusResponse,
  PacketTracerLaunchRequest,
  PacketTracerLaunchResponse,
  PacketTracerTerminateRequest,
  PacketTracerTerminateResponse,
  PacketTracerCatalogResponse,
  PTMPIpcConnectRequest,
  PTMPIpcStatusResponse,
  PTMPIpcDisconnectResponse,
  PTMPRegistrationStatusResponse,
  PTMPRegistrationGenerateRequest,
  PTMPDeviceBuildPreviewResponse,
  PTMPDeviceBuildRequest,
  PTMPDeviceBuildStatusResponse,
  PTMPDeviceBuildCancelResponse,
  PTMPLinkBuildPreviewResponse,
  PTMPLinkBuildRequest,
  PTMPLinkBuildStatusResponse,
  PTMPLinkBuildCancelResponse,
  PTMPConfigPreviewResponse,
  PTMPConfigApplyRequest,
  PTMPConfigStatusResponse,
  PTMPConfigCancelResponse,
  ConnectivityPreviewResponse,
  ConnectivityRunRequest,
  ConnectivityStatusResponse,
  ConnectivityCancelResponse,
  ConnectivityMatrix,
  ConnectivityTestItem,
} from '../types/packet_tracer';

const BASE_PREFIX = '/api/packet-tracer';

export const getPacketTracerStatus = async (): Promise<PacketTracerStatusResponse> => {
  return apiFetch<PacketTracerStatusResponse>(`${BASE_PREFIX}/status`);
};

export const launchPacketTracer = async (
  req: PacketTracerLaunchRequest = {}
): Promise<PacketTracerLaunchResponse> => {
  return apiFetch<PacketTracerLaunchResponse>(`${BASE_PREFIX}/launch`, {
    method: 'POST',
    body: JSON.stringify(req),
  });
};

export const terminatePacketTracer = async (
  req: PacketTracerTerminateRequest = {}
): Promise<PacketTracerTerminateResponse> => {
  return apiFetch<PacketTracerTerminateResponse>(`${BASE_PREFIX}/terminate`, {
    method: 'POST',
    body: JSON.stringify(req),
  });
};

export const getPacketTracerCatalog = async (): Promise<PacketTracerCatalogResponse> => {
  return apiFetch<PacketTracerCatalogResponse>(`${BASE_PREFIX}/catalog`);
};

export const getIpcStatus = async (): Promise<PTMPIpcStatusResponse> => {
  return apiFetch<PTMPIpcStatusResponse>(`${BASE_PREFIX}/ipc/status`);
};

export const connectIpc = async (
  req: PTMPIpcConnectRequest = {}
): Promise<PTMPIpcStatusResponse> => {
  return apiFetch<PTMPIpcStatusResponse>(`${BASE_PREFIX}/ipc/connect`, {
    method: 'POST',
    body: JSON.stringify(req),
  });
};

export const disconnectIpc = async (): Promise<PTMPIpcDisconnectResponse> => {
  return apiFetch<PTMPIpcDisconnectResponse>(`${BASE_PREFIX}/ipc/disconnect`, {
    method: 'POST',
  });
};

export const getRegistrationStatus = async (): Promise<PTMPRegistrationStatusResponse> => {
  return apiFetch<PTMPRegistrationStatusResponse>(`${BASE_PREFIX}/registration/status`);
};

export const generateRegistration = async (
  req: PTMPRegistrationGenerateRequest = {}
): Promise<PTMPRegistrationStatusResponse> => {
  return apiFetch<PTMPRegistrationStatusResponse>(`${BASE_PREFIX}/registration/generate`, {
    method: 'POST',
    body: JSON.stringify(req),
  });
};

export const previewDeviceBuild = async (
  projectId: string
): Promise<PTMPDeviceBuildPreviewResponse> => {
  return apiFetch<PTMPDeviceBuildPreviewResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/preview`
  );
};

export const executeDeviceBuild = async (
  projectId: string,
  req: PTMPDeviceBuildRequest = {}
): Promise<PTMPDeviceBuildStatusResponse> => {
  return apiFetch<PTMPDeviceBuildStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/devices`,
    {
      method: 'POST',
      body: JSON.stringify(req),
    }
  );
};

export const getDeviceBuildStatus = async (
  projectId: string
): Promise<PTMPDeviceBuildStatusResponse> => {
  return apiFetch<PTMPDeviceBuildStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/status`
  );
};

export const cancelDeviceBuild = async (
  projectId: string
): Promise<PTMPDeviceBuildCancelResponse> => {
  return apiFetch<PTMPDeviceBuildCancelResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/cancel`,
    {
      method: 'POST',
    }
  );
};

export const previewLinkBuild = async (
  projectId: string
): Promise<PTMPLinkBuildPreviewResponse> => {
  return apiFetch<PTMPLinkBuildPreviewResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/links/preview`
  );
};

export const executeLinkBuild = async (
  projectId: string,
  req: PTMPLinkBuildRequest = {}
): Promise<PTMPLinkBuildStatusResponse> => {
  return apiFetch<PTMPLinkBuildStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/links`,
    {
      method: 'POST',
      body: JSON.stringify(req),
    }
  );
};

export const getLinkBuildStatus = async (
  projectId: string
): Promise<PTMPLinkBuildStatusResponse> => {
  return apiFetch<PTMPLinkBuildStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/links/status`
  );
};

export const cancelLinkBuild = async (
  projectId: string
): Promise<PTMPLinkBuildCancelResponse> => {
  return apiFetch<PTMPLinkBuildCancelResponse>(
    `${BASE_PREFIX}/projects/${projectId}/build/links/cancel`,
    {
      method: 'POST',
    }
  );
};

export const previewConfiguration = async (
  projectId: string,
  req: PTMPConfigApplyRequest = {}
): Promise<PTMPConfigPreviewResponse> => {
  return apiFetch<PTMPConfigPreviewResponse>(
    `${BASE_PREFIX}/projects/${projectId}/configure/preview`,
    {
      method: 'POST',
      body: JSON.stringify(req),
    }
  );
};

export const applyConfiguration = async (
  projectId: string,
  req: PTMPConfigApplyRequest = {}
): Promise<PTMPConfigStatusResponse> => {
  return apiFetch<PTMPConfigStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/configure/apply`,
    {
      method: 'POST',
      body: JSON.stringify(req),
    }
  );
};

export const getConfigurationStatus = async (
  projectId: string
): Promise<PTMPConfigStatusResponse> => {
  return apiFetch<PTMPConfigStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/configure/status`
  );
};

export const cancelConfiguration = async (
  projectId: string
): Promise<PTMPConfigCancelResponse> => {
  return apiFetch<PTMPConfigCancelResponse>(
    `${BASE_PREFIX}/projects/${projectId}/configure/cancel`,
    {
      method: 'POST',
    }
  );
};

// =============================================================================
// TASK 11 — LIVE NETWORK CONNECTIVITY & VALIDATION API
// =============================================================================

export const previewConnectivity = async (
  projectId: string,
  includeTraceroute: boolean = true
): Promise<ConnectivityPreviewResponse> => {
  return apiFetch<ConnectivityPreviewResponse>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/preview?include_traceroute=${includeTraceroute}`,
    {
      method: 'POST',
    }
  );
};

export const runConnectivity = async (
  projectId: string,
  req: ConnectivityRunRequest = {}
): Promise<ConnectivityStatusResponse> => {
  return apiFetch<ConnectivityStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/run`,
    {
      method: 'POST',
      body: JSON.stringify(req),
    }
  );
};

export const getConnectivityStatus = async (
  projectId: string
): Promise<ConnectivityStatusResponse> => {
  return apiFetch<ConnectivityStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/status`
  );
};

export const getConnectivityResults = async (
  projectId: string
): Promise<ConnectivityTestItem[]> => {
  return apiFetch<ConnectivityTestItem[]>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/results`
  );
};

export const getConnectivityMatrix = async (
  projectId: string
): Promise<ConnectivityMatrix> => {
  return apiFetch<ConnectivityMatrix>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/matrix`
  );
};

export const cancelConnectivity = async (
  projectId: string
): Promise<ConnectivityCancelResponse> => {
  return apiFetch<ConnectivityCancelResponse>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/cancel`,
    {
      method: 'POST',
    }
  );
};

export const retryFailedConnectivity = async (
  projectId: string,
  req: ConnectivityRunRequest = {}
): Promise<ConnectivityStatusResponse> => {
  return apiFetch<ConnectivityStatusResponse>(
    `${BASE_PREFIX}/projects/${projectId}/connectivity/retry`,
    {
      method: 'POST',
      body: JSON.stringify(req),
    }
  );
};




