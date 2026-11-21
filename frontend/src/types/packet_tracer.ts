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

export type PTMPConfigItemStatus = 'pending' | 'configuring' | 'success' | 'failed' | 'skipped';

export interface PTMPInterfaceConfigItem {
  port_name: string;
  untm_name?: string | null;
  ip_address?: string | null;
  subnet_mask?: string | null;
  prefix_len?: number | null;
  vlan_id?: number | null;
  port_mode?: 'access' | 'trunk' | 'routed' | 'svi_management' | 'host_ip' | null;
  status: PTMPConfigItemStatus;
  error_message?: string | null;
  operational_status?: 'up' | 'down' | 'unknown';
}

export interface PTMPStaticRouteItem {
  network: string;
  subnet_mask: string;
  next_hop: string;
  description?: string | null;
  status: 'pending' | 'success' | 'failed';
}

export interface PTMPDeviceConfigPlan {
  untm_device_id: string;
  pt_device_name: string;
  hostname: string;
  device_role: string;
  model_name: string;
  is_cisco_ios: boolean;
  is_end_host: boolean;
  interfaces: PTMPInterfaceConfigItem[];
  static_routes: PTMPStaticRouteItem[];
  vlans: Array<{ vlan_id: number; name: string }>;
  default_gateway?: string | null;
  commands: string[];
  status: PTMPConfigItemStatus;
  error_message?: string | null;
  output_logs: string[];
}

export interface PTMPConfigPreviewResponse {
  project_id: string;
  project_name: string;
  ipc_ready: boolean;
  devices_ready: boolean;
  links_ready: boolean;
  total_devices: number;
  addressing_generated: boolean;
  devices: PTMPDeviceConfigPlan[];
  warnings: string[];
}

export interface PTMPConfigApplyRequest {
  generate_missing_addressing?: boolean;
  save_to_startup?: boolean;
  device_ids?: string[];
  retry_failed_only?: boolean;
}

export interface PTMPConfigStatusResponse {
  project_id: string;
  config_id: string;
  status: 'idle' | 'configuring' | 'completed' | 'partial' | 'failed' | 'cancelled';
  total_devices: number;
  configured_count: number;
  failed_count: number;
  skipped_count: number;
  devices: PTMPDeviceConfigPlan[];
  started_at?: string | null;
  completed_at?: string | null;
  message: string;
}

export interface PTMPConfigCancelResponse {
  success: boolean;
  message: string;
}

// =============================================================================
// TASK 11 — LIVE NETWORK CONNECTIVITY & VALIDATION TYPES
// =============================================================================

export interface ConnectivityHopInfo {
  hop_number: number;
  latency_ms?: number | null;
  ip_address: string;
  resolved_device?: string | null;
}

export type ConnectivityStatusType = 'pending' | 'running' | 'passed' | 'failed' | 'timeout' | 'unsupported';

export interface ConnectivityTestItem {
  test_id: string;
  category: 'default_gateway' | 'local_subnet' | 'router_p2p' | 'inter_subnet' | 'server_reachability';
  test_type: 'ping' | 'traceroute';
  source_device_id: string;
  source_device_name: string;
  source_device_role: string;
  source_ip: string;
  target_device_id: string;
  target_device_name: string;
  target_device_role: string;
  target_ip: string;
  command: string;
  expected_path: string[];
  status: ConnectivityStatusType;
  raw_output: string;
  packets_sent: number;
  packets_received: number;
  packet_loss_percent: number;
  min_rtt_ms?: number | null;
  avg_rtt_ms?: number | null;
  max_rtt_ms?: number | null;
  hops: ConnectivityHopInfo[];
  duration_seconds: number;
  diagnostic?: string | null;
  potential_causes: string[];
  remediation_suggestions: string[];
  executed_at?: string | null;
}

export interface ConnectivityMatrixCell {
  source_device: string;
  target_device: string;
  status: 'pass' | 'fail' | 'timeout' | 'not_tested' | 'unsupported';
  loss_percent?: number | null;
  rtt_avg_ms?: number | null;
}

export interface ConnectivityMatrix {
  device_names: string[];
  cells: ConnectivityMatrixCell[];
  pass_rate_percent: number;
}

export interface DeviceDiagnosticInfo {
  device_name: string;
  device_role: string;
  ip_addresses: string[];
  default_gateway?: string | null;
  interfaces_up: string[];
  interfaces_down: string[];
  arp_entries: Array<Record<string, string>>;
  static_routes: Array<Record<string, string>>;
  vlans: Array<Record<string, any>>;
  status: 'healthy' | 'warning' | 'error' | 'unverified';
  issues_found: string[];
}

export interface ConnectivityPreviewResponse {
  project_id: string;
  project_name: string;
  ipc_ready: boolean;
  devices_ready: boolean;
  links_ready: boolean;
  total_tests: number;
  categories: string[];
  tests: ConnectivityTestItem[];
  matrix: ConnectivityMatrix;
  warnings: string[];
}

export interface ConnectivityRunRequest {
  test_ids?: string[];
  categories?: string[];
  retry_failed_only?: boolean;
  include_traceroute?: boolean;
  timeout_per_test_sec?: number;
}

export interface ConnectivityStatusResponse {
  project_id: string;
  run_id: string;
  status: 'idle' | 'running' | 'completed' | 'partial' | 'failed' | 'cancelled';
  total_tests: number;
  passed_count: number;
  failed_count: number;
  timeout_count: number;
  unsupported_count: number;
  pass_rate_percent: number;
  tests: ConnectivityTestItem[];
  matrix: ConnectivityMatrix;
  device_diagnostics: DeviceDiagnosticInfo[];
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds: number;
  message: string;
}

export interface ConnectivityCancelResponse {
  success: boolean;
  message: string;
}





