/**
 * TypeScript types for Advanced Cisco Routing Protocol Automation Engine.
 */

export type RoutingProtocolType =
  | 'STATIC'
  | 'DEFAULT'
  | 'FLOATING_STATIC'
  | 'RIP'
  | 'OSPF'
  | 'EIGRP';

export interface StaticRouteConfig {
  destination_network: string;
  netmask: string;
  next_hop?: string | null;
  exit_interface?: string | null;
  administrative_distance: number;
  tag?: number | null;
  name?: string | null;
  is_default: boolean;
  is_floating: boolean;
  description?: string | null;
}

export interface RIPConfig {
  version: number;
  auto_summary: boolean;
  networks: string[];
  passive_interfaces: string[];
  default_information_originate: boolean;
}

export interface OSPFNetworkConfig {
  network: string;
  wildcard_mask: string;
  area: string;
}

export interface OSPFConfig {
  process_id: number;
  router_id?: string | null;
  networks: OSPFNetworkConfig[];
  passive_interfaces: string[];
  default_information_originate: boolean;
  reference_bandwidth_mbps?: number | null;
}

export interface EIGRPNetworkConfig {
  network: string;
  wildcard_mask?: string | null;
}

export interface EIGRPConfig {
  as_number: number;
  auto_summary: boolean;
  networks: EIGRPNetworkConfig[];
  passive_interfaces: string[];
  router_id?: string | null;
}

export interface RouteRedistributionConfig {
  source_protocol: string;
  target_protocol: string;
  metric?: number | null;
  subnets: boolean;
}

export interface RouterRoutingProfile {
  device_id: string;
  device_name: string;
  device_model: string;
  is_multilayer_switch: boolean;
  protocols: RoutingProtocolType[];
  static_routes: StaticRouteConfig[];
  rip_config?: RIPConfig | null;
  ospf_config?: OSPFConfig | null;
  eigrp_config?: EIGRPConfig | null;
  redistributions: RouteRedistributionConfig[];
}

export interface RoutingTopologyPlan {
  plan_id: string;
  project_id: string;
  primary_protocol: RoutingProtocolType;
  has_backup_routing: boolean;
  router_profiles: Record<string, RouterRoutingProfile>;
  summary_description: string;
  warnings: string[];
}

export interface RouteTableEntry {
  protocol_code: string;
  protocol_name: string;
  prefix: string;
  administrative_distance?: number | null;
  metric?: number | null;
  next_hop: string;
  interface?: string | null;
  is_candidate_default: boolean;
}

export interface OSPFNeighborState {
  neighbor_id: string;
  priority: number;
  state: string;
  dead_time: string;
  address: string;
  interface: string;
}

export interface EIGRPNeighborState {
  neighbor_ip: string;
  interface: string;
  hold_time: number;
  uptime: string;
  srtt_ms: number;
}

export interface RoutingOperationalState {
  device_name: string;
  is_router: boolean;
  installed_routes: RouteTableEntry[];
  active_protocols: string[];
  passive_interfaces: string[];
  ospf_neighbors: OSPFNeighborState[];
  eigrp_neighbors: EIGRPNeighborState[];
  is_converged: boolean;
  discrepancies: string[];
}

