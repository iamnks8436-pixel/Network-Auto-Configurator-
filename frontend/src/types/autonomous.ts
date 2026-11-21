/**
 * TypeScript interfaces for Autonomous Network Engineer Core & Intelligent Deployment Orchestrator.
 */

export type AutonomyMode = 'PLAN_ONLY' | 'APPROVAL_REQUIRED' | 'AUTONOMOUS_LAB';

export type AutonomousState =
  | 'CREATED'
  | 'INTERPRETING_INTENT'
  | 'ANALYZING_TOPOLOGY'
  | 'DETECTING_CAPABILITIES'
  | 'DESIGNING_NETWORK'
  | 'GENERATING_PLAN'
  | 'VALIDATING_PLAN'
  | 'AWAITING_APPROVAL'
  | 'DEPLOYING'
  | 'CONFIGURING'
  | 'VERIFYING'
  | 'TESTING_CONNECTIVITY'
  | 'DIAGNOSING'
  | 'REPAIRING'
  | 'REVERIFYING'
  | 'SAVING_PROJECT'
  | 'COMPLETED'
  | 'PARTIALLY_COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export interface NetworkObjectiveRequest {
  project_id: string;
  objective_text: string;
  autonomy_mode?: AutonomyMode;
  target_protocols?: string[];
  auto_save_project?: boolean;
  max_repair_attempts?: number;
}

export interface InterpretedObjective {
  objective_id: string;
  category: string;
  description: string;
  target_devices: string[];
  parameters: Record<string, any>;
  prerequisites: string[];
  confidence: number;
}

export interface InterpretedIntent {
  project_id: string;
  raw_prompt: string;
  primary_goal: string;
  detected_protocols: string[];
  objectives: InterpretedObjective[];
  required_capabilities: string[];
  missing_requirements: string[];
  contradictions: string[];
  is_deployable: boolean;
}

export interface DeviceCapabilityModel {
  model: string;
  device_type: string;
  supported_features: string[];
  unsupported_features: string[];
  verification_commands: Record<string, string>;
  known_limitations: string[];
  verification_status: string;
}

export interface CapabilityAuditReport {
  project_id: string;
  device_capabilities: Record<string, DeviceCapabilityModel>;
  supported_objectives: string[];
  unsupported_objectives: string[];
  recommendations: string[];
  is_compatible: boolean;
}

export interface SubnetDesign {
  network: string;
  prefix_length: number;
  netmask: string;
  gateway_ip?: string | null;
  gateway_device?: string | null;
  description: string;
  assigned_interfaces: Record<string, string>;
}

export interface RoutingDesign {
  protocol: string;
  autonomous_system_or_area?: string | null;
  static_routes: Array<{
    device_id: string;
    destination_network: string;
    netmask: string;
    next_hop: string;
  }>;
  dynamic_networks: Array<{
    device_id: string;
    device_name: string;
    network: string;
    wildcard: string;
    area: string;
  }>;
  router_ids: Record<string, string>;
}

export interface NetworkDesign {
  design_id: string;
  project_id: string;
  title: string;
  subnets: SubnetDesign[];
  routing: RoutingDesign;
  vlan_design: any[];
  security_policies: any[];
  gateway_assignments: Record<string, string>;
  dependencies: string[];
  design_warnings: string[];
}

export interface ConfigurationOperation {
  operation_id: string;
  device_id: string;
  device_name: string;
  device_model: string;
  technology: string;
  interface_name?: string | null;
  objective_description: string;
  commands: string[];
  prerequisites: string[];
  verification_command?: string | null;
  expected_output_pattern?: string | null;
  status: 'PENDING' | 'EXECUTED' | 'VERIFIED' | 'FAILED' | 'SKIPPED';
  execution_result?: string | null;
  error_message?: string | null;
}

export interface DeploymentPlan {
  plan_id: string;
  project_id: string;
  autonomy_mode: AutonomyMode;
  operations: ConfigurationOperation[];
  total_operations: number;
  estimated_duration_seconds: number;
  is_validated: boolean;
  validation_errors: string[];
  validation_warnings: string[];
}

export interface CLIVerificationCheck {
  check_id: string;
  device_name: string;
  command: string;
  raw_output: string;
  passed: boolean;
  observed_state: Record<string, any>;
  expected_state: Record<string, any>;
  discrepancies: string[];
}

export interface DiagnosticFinding {
  finding_id: string;
  target_device: string;
  failed_objective: string;
  symptom: string;
  is_confirmed: boolean;
  root_cause: string;
  evidence: string;
  suggested_correction: string;
  confidence_percent: number;
}

export interface RepairAction {
  repair_id: string;
  attempt_number: number;
  target_device: string;
  finding_id: string;
  commands: string[];
  description: string;
  is_safe: boolean;
  status: string;
  result_message?: string | null;
}

export interface AutonomousDeploymentStatus {
  deployment_id: string;
  project_id: string;
  state: AutonomousState;
  autonomy_mode: AutonomyMode;
  current_stage: string;
  current_device?: string | null;
  current_operation?: string | null;
  progress_percent: number;
  start_time: string;
  updated_at: string;
  end_time?: string | null;
  is_active: boolean;
  requires_approval: boolean;
  approval_prompt?: string | null;
  logs: string[];
  errors: string[];
  warnings: string[];
  device_count: number;
  link_count: number;
  configured_count: number;
  verified_count: number;
  connectivity_pass_rate: number;
  repair_attempt_count: number;
  max_repair_attempts: number;
  project_save_status?: string | null;
  saved_project_path?: string | null;
}

export interface AutonomousDeploymentReport {
  deployment_id: string;
  project_id: string;
  project_name: string;
  user_objective: string;
  autonomy_mode: AutonomyMode;
  final_state: AutonomousState;
  total_duration_seconds: number;
  start_time: string;
  completed_time: string;
  objectives_achieved: string[];
  objectives_not_achieved: string[];
  devices_created: string[];
  links_created: Array<{ source: string; target: string }>;
  configurations_applied: Array<{ device: string; objective: string }>;
  verification_checks: CLIVerificationCheck[];
  connectivity_summary: Record<string, any>;
  diagnostic_findings: DiagnosticFinding[];
  repairs_executed: RepairAction[];
  project_save_status: string;
  saved_project_path?: string | null;
  remaining_issues: string[];
  executive_summary: string;
}

