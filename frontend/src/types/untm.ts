export type DeviceRole =
  | 'router'
  | 'switch_l2'
  | 'switch_l3'
  | 'firewall'
  | 'pc_host'
  | 'server'
  | 'cloud'
  | 'unknown'
  // Legacy aliases
  | 'switch'
  | 'host'
  | 'access_point';

export type DeviceType = DeviceRole;

export type LinkType =
  | 'ethernet'
  | 'fast_ethernet'
  | 'gigabit_ethernet'
  | 'ten_gigabit_ethernet'
  | 'serial'
  | 'fiber'
  | 'wireless'
  | 'loopback'
  | 'virtual'
  | 'unknown';

export type InterfaceType =
  | 'physical'
  | 'loopback'
  | 'vlan'
  | 'port_channel'
  | 'subinterface'
  | 'management'
  | 'tunnel'
  | 'unknown';

export interface UNTMInterface {
  id: string;
  name: string;
  interface_type?: InterfaceType | string;
  ipv4_address?: string;
  ipv4_prefix_len?: number;
  ipv6_address?: string;
  mac_address?: string;
  admin_state?: string;
  operational_state?: string;
  vlan_id?: number;
  description?: string;
  speed?: string;
  duplex?: string;
  metadata?: Record<string, unknown>;

  // Legacy compatibility fields
  ip_address?: string;
  subnet_mask?: string;
  enabled?: boolean;
  vlan?: number;
}

export interface UNTMDevice {
  id: string;
  hostname: string;
  name?: string;
  device_role: DeviceRole;
  device_type?: DeviceRole;
  vendor?: string;
  model?: string;
  platform?: string;
  management_ip?: string;
  position: { x: number; y: number };
  interfaces: UNTMInterface[];
  metadata?: Record<string, unknown>;
  detection_source?: string;
  confidence_score?: number;

  // Legacy field
  custom_properties?: Record<string, unknown>;
}

export interface UNTMConnection {
  id: string;
  source_device_id: string;
  source_interface?: string;
  destination_device_id: string;
  destination_interface?: string;
  target_device_id?: string;
  target_interface?: string;
  link_type: LinkType;
  link_speed?: string;
  network_segment?: string;
  subnet?: string;
  detection_source?: string;
  confidence_score?: number;
  is_unresolved?: boolean;
}

export interface UNTMTopology {
  id?: string;
  name: string;
  description?: string;
  schema_version: string;
  version?: string;
  source_platform?: string;
  created_at?: string;
  updated_at?: string;
  devices: UNTMDevice[];
  connections: UNTMConnection[];
  metadata?: Record<string, unknown>;
}

export type ValidationSeverity = 'error' | 'warning' | 'info';

export interface ValidationIssue {
  code: string;
  severity: ValidationSeverity;
  message: string;
  related_device_ids: string[];
  related_connection_ids: string[];
  suggested_correction?: string;
}

export interface ValidationResult {
  is_valid: boolean;
  total_errors: number;
  total_warnings: number;
  total_info: number;
  issues: ValidationIssue[];
}
