import type { UNTMTopology } from './untm';

export type TopologyType = 'manual' | 'screenshot' | 'pnetlab' | 'packet_tracer';

export type ProjectStatus = 'draft' | 'recognized' | 'configured' | 'ready';

export interface Project {
  id: string;
  name: string;
  description?: string | null;
  topology_type: TopologyType;
  status: ProjectStatus;
  device_count: number;
  connection_count: number;
  topology_data?: UNTMTopology | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectCreateInput {
  name: string;
  description?: string;
  topology_type: TopologyType;
  topology_data?: Record<string, unknown>;
}

export interface DashboardSummary {
  total_projects: number;
  uploaded_topologies: number;
  detected_devices: number;
  recent_projects: Project[];
}

export interface HealthStatus {
  status: 'healthy' | 'degraded' | 'offline';
  service: string;
  version: string;
  database: string;
  environment: string;
}
