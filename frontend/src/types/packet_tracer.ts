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

export type PTMPDeviceItemStatus = 'pending' | 'creating' | 'success' | 'failed' | 'skipped';
export type PTMPBuildState = 'idle' | 'building' | 'completed' | 'partial' | 'failed' | 'cancelled';

export interface PTMPDeviceBuildItem {
  untm_device_id: string;
  untm_hostname: string;
  untm_role: string;
  pt_device_type: number;
  pt_device_type_name: string;
  pt_model_name: string;
  x: number;
  y: number;
  status: PTMPDeviceItemStatus;
  pt_assigned_name?: string | null;
  pt_final_name?: string | null;
  error_message?: string | null;
  created_at?: string | null;
}

export interface PTMPDeviceBuildPreviewResponse {
  project_id: string;
  project_name: string;
  total_devices: number;
  ipc_ready: boolean;
  devices: PTMPDeviceBuildItem[];
  warnings: string[];
}

export interface PTMPDeviceBuildRequest {
  retry_failed_only?: boolean;
  device_ids?: string[];
  auto_rename?: boolean;
}

export interface PTMPDeviceBuildStatusResponse {
  project_id: string;
  build_id: string;
  status: PTMPBuildState;
  total_devices: number;
  created_count: number;
  failed_count: number;
  skipped_count: number;
  devices: PTMPDeviceBuildItem[];
  started_at?: string | null;
  completed_at?: string | null;
  message: string;
}

export interface PTMPDeviceBuildCancelResponse {
  success: boolean;
  message: string;
}

export type PTMPLinkItemStatus = 'pending' | 'creating' | 'success' | 'failed' | 'skipped';

export interface PTMPLinkBuildItem {
  untm_connection_id: string;
  source_untm_device_id: string;
  source_dev_name: string;
  source_port: string;
  dest_untm_device_id: string;
  dest_dev_name: string;
  dest_port: string;
  cable_type: string;
  connect_type_id: number;
  status: PTMPLinkItemStatus;
  error_message?: string | null;
  warnings: string[];
  created_at?: string | null;
}

export interface PTMPLinkBuildPreviewResponse {
  project_id: string;
  project_name: string;
  total_links: number;
  ipc_ready: boolean;
  devices_ready: boolean;
  links: PTMPLinkBuildItem[];
  warnings: string[];
}

export interface PTMPLinkBuildRequest {
  retry_failed_only?: boolean;
  link_ids?: string[];
  auto_cable_type?: boolean;
}

export interface PTMPLinkBuildStatusResponse {
  project_id: string;
  build_id: string;
  status: PTMPBuildState;
  total_links: number;
  created_count: number;
  failed_count: number;
  skipped_count: number;
  links: PTMPLinkBuildItem[];
  started_at?: string | null;
  completed_at?: string | null;
  message: string;
}

export interface PTMPLinkBuildCancelResponse {
  success: boolean;
  message: string;
}



