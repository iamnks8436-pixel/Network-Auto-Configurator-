/**
 * Types for Cisco Packet Tracer 9.0.0 Integration Bridge
 */

export interface PacketTracerInstallationStatus {
  found: boolean;
  path: string | null;
  version: string | null;
  architecture: string | null;
  is_valid: boolean;
  directory: string | null;
  error_message: string | null;
}

export interface PacketTracerProcessStatus {
  is_running: boolean;
  running_pids: number[];
  launched_by_nac: boolean;
  active_pid: number | null;
  ipc_port: number;
  ipc_listening: boolean;
}

export interface PacketTracerStatusResponse {
  status: 'ready' | 'available' | 'running' | 'not_found';
  bridge_service: string;
  installation: PacketTracerInstallationStatus;
  process: PacketTracerProcessStatus;
  default_configured_path: string;
  timestamp: string;
}

export interface PacketTracerLaunchRequest {
  target_file?: string;
  ipc_port?: number;
  no_gui?: boolean;
  timeout_seconds?: number;
}

export interface PacketTracerLaunchResponse {
  success: boolean;
  pid: number | null;
  message: string;
  ipc_port: number;
  launch_time: string;
}

export interface PacketTracerTerminateRequest {
  pid?: number;
  force?: boolean;
}

export interface PacketTracerTerminateResponse {
  success: boolean;
  terminated_pids: number[];
  message: string;
}

export interface DeviceModelMapping {
  untm_role: string;
  pt_device_type: string;
  pt_type_id: number;
  model_name: string;
  default_interfaces: string[];
  description: string;
}

export interface PacketTracerCatalogResponse {
  supported_devices: DeviceModelMapping[];
  supported_cable_types: Array<{
    id: string;
    name: string;
    pt_connect_type: number;
    recommended_for: string[];
  }>;
  total_models: number;
}

export type PTMPSessionState =
  | 'DISCONNECTED'
  | 'CONNECTING'
  | 'NEGOTIATING'
  | 'NEGOTIATION_SUCCESSFUL'
  | 'AUTHENTICATING'
  | 'AUTHENTICATION_SUCCESSFUL'
  | 'IPC_READY'
  | 'ERROR';

export interface PTMPIpcConnectRequest {
  host?: string;
  port?: number;
  app_id?: string;
  secret?: string;
  timeout?: number;
}

export interface PTMPIpcStatusResponse {
  connected: boolean;
  state: PTMPSessionState;
  server_uid: string | null;
  pt_version: string | null;
  negotiated_version: number | null;
  client_uid: string;
  app_id: string;
  connected_at: string | null;
  last_activity: string | null;
  error_message: string | null;
  auth_blocker_reason: string | null;
  host: string;
  port: number;
}

export interface PTMPIpcDisconnectResponse {
  success: boolean;
  message: string;
}

export interface PTMPRegistrationStatusResponse {
  is_registered: boolean;
  meta_utility_found: boolean;
  meta_utility_path: string | null;
  extensions_dir: string | null;
  pta_file_path: string | null;
  file_size_bytes: number;
  has_certificate: boolean;
  app_id: string;
  shared_secret: string;
  privileges: string[];
  loading_mode: string;
}

export interface PTMPRegistrationGenerateRequest {
  app_id?: string;
  shared_secret?: string;
  app_name?: string;
  version?: string;
  pt_version?: string;
}

