"""Pydantic schemas for Autonomous Network Engineer Core & Intelligent Deployment Orchestrator."""
from __future__ import annotations
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
import datetime


class AutonomyMode(str, Enum):
    """Autonomy policy modes."""
    PLAN_ONLY = "PLAN_ONLY"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    AUTONOMOUS_LAB = "AUTONOMOUS_LAB"


class AutonomousState(str, Enum):
    """20 persistent states of the Autonomous Deployment State Machine."""
    CREATED = "CREATED"
    INTERPRETING_INTENT = "INTERPRETING_INTENT"
    ANALYZING_TOPOLOGY = "ANALYZING_TOPOLOGY"
    DETECTING_CAPABILITIES = "DETECTING_CAPABILITIES"
    DESIGNING_NETWORK = "DESIGNING_NETWORK"
    GENERATING_PLAN = "GENERATING_PLAN"
    VALIDATING_PLAN = "VALIDATING_PLAN"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    DEPLOYING = "DEPLOYING"
    CONFIGURING = "CONFIGURING"
    VERIFYING = "VERIFYING"
    TESTING_CONNECTIVITY = "TESTING_CONNECTIVITY"
    DIAGNOSING = "DIAGNOSING"
    REPAIRING = "REPAIRING"
    REVERIFYING = "REVERIFYING"
    SAVING_PROJECT = "SAVING_PROJECT"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class TechnologyFeature(str, Enum):
    """Supported networking technologies in device capability registry."""
    STATIC_ROUTING = "STATIC_ROUTING"
    OSPF = "OSPF"
    EIGRP = "EIGRP"
    RIP = "RIP"
    VLAN = "VLAN"
    STP = "STP"
    RAPID_PVST = "RAPID_PVST"
    ETHERCHANNEL = "ETHERCHANNEL"
    ACL = "ACL"
    DHCP = "DHCP"
    NAT = "NAT"
    HSRP = "HSRP"
    IPV6 = "IPV6"


class NetworkObjectiveRequest(BaseModel):
    """User request for autonomous network design and deployment."""
    project_id: str
    objective_text: str = Field(..., description="Natural language or structured description of requirements")
    autonomy_mode: AutonomyMode = Field(default=AutonomyMode.APPROVAL_REQUIRED)
    target_protocols: Optional[List[str]] = Field(default=None, description="Optional explicit protocol list")
    auto_save_project: bool = Field(default=True, description="Save .pkt project in Packet Tracer upon success")
    max_repair_attempts: int = Field(default=2, ge=0, le=5, description="Max bounded repair cycles")


class InterpretedObjective(BaseModel):
    """Specific interpreted requirement."""
    objective_id: str
    category: str  # "ROUTING", "SWITCHING", "SECURITY", "ADDRESSING", "CONNECTIVITY"
    description: str
    target_devices: List[str] = Field(default_factory=list)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    prerequisites: List[str] = Field(default_factory=list)
    confidence: float = 1.0


class InterpretedIntent(BaseModel):
    """Full structured interpretation of user requirements."""
    project_id: str
    raw_prompt: str
    primary_goal: str
    detected_protocols: List[str] = Field(default_factory=list)
    objectives: List[InterpretedObjective] = Field(default_factory=list)
    required_capabilities: List[TechnologyFeature] = Field(default_factory=list)
    missing_requirements: List[str] = Field(default_factory=list)
    contradictions: List[str] = Field(default_factory=list)
    is_deployable: bool = True


class DeviceCapabilityModel(BaseModel):
    """Capability specification for a device model in Packet Tracer."""
    model: str
    device_type: str  # "router", "switch", "host", "server"
    supported_features: List[TechnologyFeature]
    unsupported_features: List[TechnologyFeature]
    verification_commands: Dict[str, str] = Field(default_factory=dict)
    known_limitations: List[str] = Field(default_factory=list)
    verification_status: str = "VERIFIED"  # "VERIFIED", "PROVISIONAL", "UNSUPPORTED"


class CapabilityAuditReport(BaseModel):
    """Audit of capabilities across all devices in a topology."""
    project_id: str
    device_capabilities: Dict[str, DeviceCapabilityModel]
    supported_objectives: List[str] = Field(default_factory=list)
    unsupported_objectives: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    is_compatible: bool = True


class SubnetDesign(BaseModel):
    """Subnet allocation design."""
    network: str
    prefix_length: int
    netmask: str
    gateway_ip: Optional[str] = None
    gateway_device: Optional[str] = None
    description: str
    assigned_interfaces: Dict[str, str] = Field(default_factory=dict)  # device_id -> interface_name
    interface_ips: Dict[str, str] = Field(default_factory=dict)  # device_id -> ip_address


class RoutingDesign(BaseModel):
    """Routing topology design."""
    protocol: str  # "STATIC", "OSPF", "EIGRP", "RIP"
    autonomous_system_or_area: Optional[str] = "0"
    static_routes: List[Dict[str, str]] = Field(default_factory=list)
    dynamic_networks: List[Dict[str, Any]] = Field(default_factory=list)
    router_ids: Dict[str, str] = Field(default_factory=dict)


class NetworkDesign(BaseModel):
    """Complete network architecture design generated from intent and topology."""
    design_id: str
    project_id: str
    title: str
    subnets: List[SubnetDesign] = Field(default_factory=list)
    routing: RoutingDesign
    vlan_design: List[Dict[str, Any]] = Field(default_factory=list)
    security_policies: List[Dict[str, Any]] = Field(default_factory=list)
    gateway_assignments: Dict[str, str] = Field(default_factory=dict)  # host_name -> gateway_ip
    dependencies: List[str] = Field(default_factory=list)
    design_warnings: List[str] = Field(default_factory=list)


class ConfigurationOperation(BaseModel):
    """Individual atomic configuration operation on a device."""
    operation_id: str
    device_id: str
    device_name: str
    device_model: str
    technology: TechnologyFeature
    interface_name: Optional[str] = None
    objective_description: str
    commands: List[str] = Field(default_factory=list)
    prerequisites: List[str] = Field(default_factory=list)
    verification_command: Optional[str] = None
    expected_output_pattern: Optional[str] = None
    status: str = "PENDING"  # "PENDING", "EXECUTED", "VERIFIED", "FAILED", "SKIPPED"
    execution_result: Optional[str] = None
    error_message: Optional[str] = None


class DeploymentPlan(BaseModel):
    """Complete dependency-ordered deployment plan."""
    plan_id: str
    project_id: str
    autonomy_mode: AutonomyMode
    operations: List[ConfigurationOperation] = Field(default_factory=list)
    total_operations: int = 0
    estimated_duration_seconds: float = 0.0
    is_validated: bool = False
    validation_errors: List[str] = Field(default_factory=list)
    validation_warnings: List[str] = Field(default_factory=list)


class CLIVerificationCheck(BaseModel):
    """Live verification check executed on a device via CLI."""
    check_id: str
    device_name: str
    command: str
    raw_output: str = ""
    passed: bool = False
    observed_state: Dict[str, Any] = Field(default_factory=dict)
    expected_state: Dict[str, Any] = Field(default_factory=dict)
    discrepancies: List[str] = Field(default_factory=list)


class DiagnosticFinding(BaseModel):
    """Finding from failure diagnosis."""
    finding_id: str
    target_device: str
    failed_objective: str
    symptom: str
    is_confirmed: bool = False  # True = Confirmed root cause, False = Hypothesis
    root_cause: str
    evidence: str
    suggested_correction: str
    confidence_percent: float = 100.0


class RepairAction(BaseModel):
    """Bounded repair action generated to remediate a diagnostic finding."""
    repair_id: str
    attempt_number: int
    target_device: str
    finding_id: str
    commands: List[str]
    description: str
    is_safe: bool = True
    status: str = "PENDING"  # "PENDING", "EXECUTED", "SUCCESSFUL", "FAILED"
    result_message: Optional[str] = None


class AutonomousDeploymentStatus(BaseModel):
    """Live deployment status and progress."""
    deployment_id: str
    project_id: str
    state: AutonomousState
    autonomy_mode: AutonomyMode
    current_stage: str
    current_device: Optional[str] = None
    current_operation: Optional[str] = None
    progress_percent: float = 0.0
    start_time: str
    updated_at: str
    end_time: Optional[str] = None
    is_active: bool = True
    requires_approval: bool = False
    approval_prompt: Optional[str] = None
    logs: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    device_count: int = 0
    link_count: int = 0
    configured_count: int = 0
    verified_count: int = 0
    connectivity_pass_rate: float = 0.0
    repair_attempt_count: int = 0
    max_repair_attempts: int = 2
    project_save_status: Optional[str] = None  # "SAVED", "NOT_REQUESTED", "FAILED"
    saved_project_path: Optional[str] = None


class AutonomousDeploymentReport(BaseModel):
    """Final comprehensive network deployment, verification, and audit report."""
    deployment_id: str
    project_id: str
    project_name: str
    user_objective: str
    autonomy_mode: AutonomyMode
    final_state: AutonomousState
    total_duration_seconds: float
    start_time: str
    completed_time: str
    objectives_achieved: List[str] = Field(default_factory=list)
    objectives_not_achieved: List[str] = Field(default_factory=list)
    devices_created: List[str] = Field(default_factory=list)
    links_created: List[Dict[str, str]] = Field(default_factory=list)
    configurations_applied: List[Dict[str, Any]] = Field(default_factory=list)
    verification_checks: List[CLIVerificationCheck] = Field(default_factory=list)
    connectivity_summary: Dict[str, Any] = Field(default_factory=dict)
    diagnostic_findings: List[DiagnosticFinding] = Field(default_factory=list)
    repairs_executed: List[RepairAction] = Field(default_factory=list)
    project_save_status: str
    saved_project_path: Optional[str] = None
    remaining_issues: List[str] = Field(default_factory=list)
    executive_summary: str
