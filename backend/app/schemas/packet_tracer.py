"""Pydantic schemas for Cisco Packet Tracer integration bridge."""
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class PTMPSessionStateEnum(str, Enum):
    """PTMP session lifecycle states."""
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    NEGOTIATING = "NEGOTIATING"
    NEGOTIATION_SUCCESSFUL = "NEGOTIATION_SUCCESSFUL"
    AUTHENTICATING = "AUTHENTICATING"
    AUTHENTICATION_SUCCESSFUL = "AUTHENTICATION_SUCCESSFUL"
    IPC_READY = "IPC_READY"
    ERROR = "ERROR"


class PacketTracerInstallationStatus(BaseModel):
    """Details regarding the detected Cisco Packet Tracer installation."""
    found: bool = Field(..., description="Whether a valid Packet Tracer installation was located")
    path: Optional[str] = Field(None, description="Absolute filesystem path to PacketTracer.exe")
    version: Optional[str] = Field(None, description="Detected product/file version string (e.g. 9.0.0.810)")
    architecture: Optional[str] = Field(None, description="Binary architecture (e.g. 64-bit Windows PE)")
    is_valid: bool = Field(False, description="Whether the executable exists, is accessible, and valid")
    directory: Optional[str] = Field(None, description="Directory containing the installation")
    error_message: Optional[str] = Field(None, description="Error explanation if installation was not found or invalid")


class PacketTracerProcessStatus(BaseModel):
    """Current runtime state of the Packet Tracer application."""
    is_running: bool = Field(..., description="Whether any PacketTracer.exe instance is currently running")
    running_pids: List[int] = Field(default_factory=list, description="Process IDs of all active PacketTracer instances")
    launched_by_nac: bool = Field(False, description="Whether an instance was spawned and is tracked by NAC")
    active_pid: Optional[int] = Field(None, description="PID of the instance tracked by NAC, if any")
    ipc_port: int = Field(39000, description="Configured or target IPC TCP port")
    ipc_listening: bool = Field(False, description="Whether the IPC port is actively accepting TCP connections")


class PacketTracerStatusResponse(BaseModel):
    """Aggregate health and status report for the Packet Tracer Bridge."""
    status: str = Field(..., description="'ready', 'available', 'running', or 'not_found'")
    bridge_service: str = Field("cisco-packet-tracer-bridge", description="Name of the bridge service")
    installation: PacketTracerInstallationStatus
    process: PacketTracerProcessStatus
    default_configured_path: str = Field(..., description="Default configured path from application settings")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PacketTracerLaunchRequest(BaseModel):
    """Request payload to spawn a Packet Tracer instance."""
    target_file: Optional[str] = Field(None, description="Optional path to a .pkt or .pka file to open")
    ipc_port: Optional[int] = Field(None, description="Optional custom IPC port (defaults to 39000)")
    no_gui: bool = Field(False, description="Launch in headless / no-gui mode if supported")
    timeout_seconds: Optional[int] = Field(15, ge=1, le=60, description="Max seconds to wait for process confirmation")


class PacketTracerLaunchResponse(BaseModel):
    """Response returned upon launching Packet Tracer."""
    success: bool = Field(..., description="Whether the process was spawned successfully")
    pid: Optional[int] = Field(None, description="Process ID of the spawned instance")
    message: str = Field(..., description="Diagnostic outcome message")
    ipc_port: int = Field(39000, description="IPC port configured for this instance")
    launch_time: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PacketTracerTerminateRequest(BaseModel):
    """Request payload to terminate a Packet Tracer instance."""
    pid: Optional[int] = Field(None, description="Specific PID to terminate (if omitted, terminates the NAC-managed PID)")
    force: bool = Field(True, description="Whether to forcibly terminate the process tree")


class PacketTracerTerminateResponse(BaseModel):
    """Response returned after terminating Packet Tracer."""
    success: bool = Field(..., description="Whether termination succeeded")
    terminated_pids: List[int] = Field(default_factory=list, description="PIDs that were stopped")
    message: str = Field(..., description="Outcome message")


class DeviceModelMapping(BaseModel):
    """Information about a supported Cisco Packet Tracer device model."""
    untm_role: str = Field(..., description="UNTM role (e.g. router, switch_l2, host_pc)")
    pt_device_type: str = Field(..., description="Internal PT Device Type name (e.g. eRouter, eSwitch)")
    pt_type_id: int = Field(..., description="Internal numeric type ID in PT IPC (e.g. 0 for router)")
    model_name: str = Field(..., description="Packet Tracer model name string (e.g. 2911, 2960-24TT)")
    default_interfaces: List[str] = Field(default_factory=list, description="Built-in physical interfaces")
    description: str = Field(..., description="Brief description of the device")


class PacketTracerCatalogResponse(BaseModel):
    """Catalog of verified Packet Tracer supported devices and connection types."""
    supported_devices: List[DeviceModelMapping]
    supported_cable_types: List[Dict[str, Any]]
    total_models: int


class PTMPIpcConnectRequest(BaseModel):
    """Request payload to initiate a PTMP IPC handshake with Packet Tracer."""
    host: str = Field("127.0.0.1", description="Hostname or IP of Packet Tracer IPC server")
    port: int = Field(39000, description="TCP port configured for IPC")
    app_id: str = Field("net.netacad.cisco.ipctest", description="Application ID for IPC identification")
    secret: str = Field("cisco", description="Shared secret for MD5 challenge-response")
    timeout: float = Field(5.0, ge=1.0, le=30.0, description="Handshake timeout in seconds")


class PTMPIpcStatusResponse(BaseModel):
    """Current status of the PTMP IPC session."""
    connected: bool = Field(..., description="Whether TCP socket is connected")
    state: PTMPSessionStateEnum = Field(..., description="Current PTMP session lifecycle state")
    server_uid: Optional[str] = Field(None, description="Unique identifier of the PT server instance")
    pt_version: Optional[str] = Field(None, description="Packet Tracer version detected from PTMP handshake")
    negotiated_version: Optional[int] = Field(None, description="Negotiated PTMP protocol version")
    client_uid: str = Field(..., description="Unique client identifier used in negotiation")
    app_id: str = Field(..., description="Application ID used for authentication")
    connected_at: Optional[datetime] = Field(None, description="Timestamp when connection was established")
    last_activity: Optional[datetime] = Field(None, description="Timestamp of most recent frame transmission or reception")
    error_message: Optional[str] = Field(None, description="Details of any connection or handshake failure")
    auth_blocker_reason: Optional[str] = Field(None, description="Documented explanation if authentication was blocked")
    host: str = Field("127.0.0.1", description="Target host")
    port: int = Field(39000, description="Target port")


class PTMPIpcDisconnectResponse(BaseModel):
    """Response returned upon terminating the PTMP IPC session."""
    success: bool = Field(..., description="Whether disconnect succeeded")
    message: str = Field(..., description="Outcome message")


class PTMPRegistrationStatusResponse(BaseModel):
    """Status of Cisco Packet Tracer ExApp metadata and registration."""
    is_registered: bool = Field(..., description="Whether NAC ExApp .pta is installed and valid")
    meta_utility_found: bool = Field(..., description="Whether Cisco meta.exe utility was located")
    meta_utility_path: Optional[str] = Field(None, description="Path to meta.exe")
    extensions_dir: Optional[str] = Field(None, description="Packet Tracer extensions directory")
    pta_file_path: Optional[str] = Field(None, description="Path to registered .pta file")
    file_size_bytes: int = Field(0, description="Size of .pta file in bytes")
    has_certificate: bool = Field(False, description="Whether digital certificate was generated")
    app_id: str = Field("net.netacad.cisco.ipctest", description="Registered application identifier")
    shared_secret: str = Field("cisco", description="Shared secret key")
    privileges: List[str] = Field(default_factory=list, description="Configured security privileges")
    loading_mode: str = Field("ON_DEMAND", description="Startup mode")


class PTMPRegistrationGenerateRequest(BaseModel):
    """Request payload to generate and register NAC ExApp metadata."""
    app_id: str = Field("net.netacad.cisco.ipctest", description="Application ID")
    shared_secret: str = Field("cisco", description="Shared secret")
    app_name: str = Field("Network Auto-Configurator", description="Application display name")
    version: str = Field("1.0", description="Version string")
    pt_version: str = Field("9.0", description="Target Packet Tracer version")


class PTMPDeviceBuildItem(BaseModel):
    """Status and mapping of an individual device being created in Packet Tracer."""
    untm_device_id: str = Field(..., description="Original UNTM device ID")
    untm_hostname: str = Field(..., description="Original UNTM hostname")
    untm_role: str = Field(..., description="UNTM device role")
    pt_device_type: int = Field(..., description="Packet Tracer numeric DeviceType integer")
    pt_device_type_name: str = Field(..., description="Packet Tracer DeviceType label")
    pt_model_name: str = Field(..., description="Hardware model name")
    x: float = Field(..., description="Target X coordinate")
    y: float = Field(..., description="Target Y coordinate")
    status: str = Field("pending", description="Build state: 'pending', 'creating', 'success', 'failed', 'skipped'")
    pt_assigned_name: Optional[str] = Field(None, description="Identifier returned by Packet Tracer (e.g. Router0)")
    pt_final_name: Optional[str] = Field(None, description="Final renamed hostname in Packet Tracer")
    error_message: Optional[str] = Field(None, description="Error reason if failed")
    created_at: Optional[datetime] = Field(None, description="Timestamp of creation")


class PTMPDeviceBuildPreviewResponse(BaseModel):
    """Preview of device creation plan before executing on Packet Tracer."""
    project_id: str
    project_name: str
    total_devices: int
    ipc_ready: bool
    devices: List[PTMPDeviceBuildItem]
    warnings: List[str] = Field(default_factory=list)


class PTMPDeviceBuildRequest(BaseModel):
    """Options for executing automatic device creation in Packet Tracer."""
    retry_failed_only: bool = Field(False, description="Only build devices that previously failed or were skipped")
    device_ids: Optional[List[str]] = Field(None, description="Subset of UNTM device IDs to build; builds all if omitted")
    auto_rename: bool = Field(True, description="Rename Packet Tracer device from default (e.g. Router0) to UNTM hostname")


class PTMPDeviceBuildStatusResponse(BaseModel):
    """Aggregated progress and result of a Packet Tracer device build task."""
    project_id: str
    build_id: str
    status: str = Field(..., description="Build lifecycle state: 'idle', 'building', 'completed', 'partial', 'failed', 'cancelled'")
    total_devices: int
    created_count: int
    failed_count: int
    skipped_count: int
    devices: List[PTMPDeviceBuildItem]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    message: str


class PTMPDeviceBuildCancelResponse(BaseModel):
    """Response returned upon requesting cancellation of a build."""
    success: bool
    message: str


class PTMPLinkBuildItem(BaseModel):
    """Individual connection item mapped for creation in Cisco Packet Tracer."""
    untm_connection_id: str
    source_untm_device_id: str
    source_dev_name: str
    source_port: str
    dest_untm_device_id: str
    dest_dev_name: str
    dest_port: str
    cable_type: str = Field(default="straight", description="Logical cable type name (e.g. straight, crossover, fiber, serial)")
    connect_type_id: int = Field(default=8100, description="Packet Tracer ConnectType integer constant (e.g. 8100 for ETHERNET_STRAIGHT)")
    status: str = Field("pending", description="Link creation state: 'pending', 'creating', 'success', 'failed', 'skipped'")
    error_message: Optional[str] = Field(None, description="Failure reason if creation failed")
    warnings: List[str] = Field(default_factory=list, description="Any interface or cable mapping caveats")
    created_at: Optional[datetime] = Field(None, description="Timestamp of successful creation")


class PTMPLinkBuildPreviewResponse(BaseModel):
    """Preview of connection and cable creation plan before executing in Packet Tracer."""
    project_id: str
    project_name: str
    total_links: int
    ipc_ready: bool
    devices_ready: bool = Field(..., description="Whether required devices currently exist in Packet Tracer")
    links: List[PTMPLinkBuildItem]
    warnings: List[str] = Field(default_factory=list)


class PTMPLinkBuildRequest(BaseModel):
    """Options for executing automatic cable and link creation in Packet Tracer."""
    retry_failed_only: bool = Field(False, description="Only build links that previously failed or were skipped")
    link_ids: Optional[List[str]] = Field(None, description="Subset of UNTM connection IDs to build; builds all if omitted")
    auto_cable_type: bool = Field(True, description="Automatically select optimal cable type (Straight, Crossover, Fiber, Serial)")


class PTMPLinkBuildStatusResponse(BaseModel):
    """Aggregated progress and result of a Packet Tracer cable/link build task."""
    project_id: str
    build_id: str
    status: str = Field(..., description="Link build lifecycle state: 'idle', 'building', 'completed', 'partial', 'failed', 'cancelled'")
    total_links: int
    created_count: int
    failed_count: int
    skipped_count: int
    links: List[PTMPLinkBuildItem]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    message: str


class PTMPLinkBuildCancelResponse(BaseModel):
    """Response returned upon requesting cancellation of an active link build."""
    success: bool
    message: str


# ==============================================================================
# TASK 10: Automatic Network Configuration Schemas
# ==============================================================================

class PTMPInterfaceConfigItem(BaseModel):
    """Configuration planned or applied to an individual device interface."""
    port_name: str
    untm_name: Optional[str] = None
    ip_address: Optional[str] = None
    subnet_mask: Optional[str] = None
    prefix_len: Optional[int] = None
    vlan_id: Optional[int] = None
    port_mode: Optional[str] = Field(None, description="'access', 'trunk', or 'routed'")
    status: str = Field("pending", description="'pending', 'configuring', 'success', 'failed', 'skipped'")
    error_message: Optional[str] = None
    operational_status: Optional[str] = Field("unknown", description="'up', 'down', 'unknown'")


class PTMPStaticRouteItem(BaseModel):
    """A static routing entry planned or installed on a router."""
    network: str
    subnet_mask: str
    next_hop: str
    description: Optional[str] = None
    status: str = Field("pending", description="'pending', 'success', 'failed'")


class PTMPDeviceConfigPlan(BaseModel):
    """Aggregated network configuration blueprint and execution state for a single device."""
    untm_device_id: str
    pt_device_name: str
    hostname: str
    device_role: str
    model_name: str
    is_cisco_ios: bool = True
    is_end_host: bool = False
    interfaces: List[PTMPInterfaceConfigItem] = Field(default_factory=list)
    static_routes: List[PTMPStaticRouteItem] = Field(default_factory=list)
    vlans: List[Dict[str, Any]] = Field(default_factory=list)
    default_gateway: Optional[str] = None
    commands: List[str] = Field(default_factory=list, description="IOS CLI command sequence")
    status: str = Field("pending", description="'pending', 'configuring', 'success', 'failed', 'skipped'")
    error_message: Optional[str] = None
    output_logs: List[str] = Field(default_factory=list, description="Raw CLI output from Packet Tracer")


class PTMPConfigPreviewResponse(BaseModel):
    """Preview of network configuration before applying changes to Cisco Packet Tracer."""
    project_id: str
    project_name: str
    ipc_ready: bool
    devices_ready: bool
    links_ready: bool
    total_devices: int
    addressing_generated: bool
    devices: List[PTMPDeviceConfigPlan]
    warnings: List[str] = Field(default_factory=list)


class PTMPConfigApplyRequest(BaseModel):
    """Execution options for applying network configuration."""
    generate_missing_addressing: bool = Field(True, description="Generate structured addressing plan if source UNTM lacks IPs")
    save_to_startup: bool = Field(True, description="Execute 'write memory' on Cisco IOS devices after configuration")
    device_ids: Optional[List[str]] = Field(None, description="Subset of UNTM device IDs to configure; configures all if omitted")
    retry_failed_only: bool = Field(False, description="Only apply configuration to devices that previously failed")


class PTMPConfigStatusResponse(BaseModel):
    """Execution lifecycle and per-device status of a Packet Tracer network configuration task."""
    project_id: str
    config_id: str
    status: str = Field(..., description="'idle', 'configuring', 'completed', 'partial', 'failed', 'cancelled'")
    total_devices: int
    configured_count: int
    failed_count: int
    skipped_count: int
    devices: List[PTMPDeviceConfigPlan]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    message: str


class PTMPConfigCancelResponse(BaseModel):
    """Response returned upon requesting cancellation of an active configuration process."""
    success: bool
    message: str


# ==============================================================================
# TASK 11: Live Network Connectivity Testing & Validation Schemas
# ==============================================================================

class ConnectivityHopInfo(BaseModel):
    """Hop details from a traceroute test."""
    hop_number: int
    latency_ms: Optional[float] = None
    ip_address: str
    resolved_device: Optional[str] = None


class ConnectivityTestItem(BaseModel):
    """An individual network reachability test definition and outcome."""
    test_id: str
    category: str = Field(..., description="'default_gateway', 'local_subnet', 'router_p2p', 'inter_subnet', 'server_reachability'")
    test_type: str = Field("ping", description="'ping' or 'traceroute'")
    source_device_id: str
    source_device_name: str
    source_device_role: str
    source_ip: str
    target_device_id: str
    target_device_name: str
    target_device_role: str
    target_ip: str
    command: str
    expected_path: List[str] = Field(default_factory=list)
    status: str = Field("pending", description="'pending', 'running', 'passed', 'failed', 'timeout', 'unsupported'")
    raw_output: str = ""
    packets_sent: int = 0
    packets_received: int = 0
    packet_loss_percent: float = 0.0
    min_rtt_ms: Optional[float] = None
    avg_rtt_ms: Optional[float] = None
    max_rtt_ms: Optional[float] = None
    hops: List[ConnectivityHopInfo] = Field(default_factory=list)
    duration_seconds: float = 0.0
    diagnostic: Optional[str] = None
    potential_causes: List[str] = Field(default_factory=list)
    remediation_suggestions: List[str] = Field(default_factory=list)
    executed_at: Optional[datetime] = None


class ConnectivityMatrixCell(BaseModel):
    """Point-to-point communication cell in the connectivity matrix."""
    source_device: str
    target_device: str
    status: str = Field("not_tested", description="'pass', 'fail', 'timeout', 'not_tested', 'unsupported'")
    loss_percent: Optional[float] = None
    rtt_avg_ms: Optional[float] = None


class ConnectivityMatrix(BaseModel):
    """NxN communication grid between all network nodes."""
    device_names: List[str]
    cells: List[ConnectivityMatrixCell]
    pass_rate_percent: float = 0.0


class DeviceDiagnosticInfo(BaseModel):
    """Live state inspection and diagnostics for an individual device."""
    device_name: str
    device_role: str
    ip_addresses: List[str] = Field(default_factory=list)
    default_gateway: Optional[str] = None
    interfaces_up: List[str] = Field(default_factory=list)
    interfaces_down: List[str] = Field(default_factory=list)
    arp_entries: List[Dict[str, str]] = Field(default_factory=list)
    static_routes: List[Dict[str, str]] = Field(default_factory=list)
    vlans: List[Dict[str, Any]] = Field(default_factory=list)
    status: str = Field("healthy", description="'healthy', 'warning', 'error', 'unverified'")
    issues_found: List[str] = Field(default_factory=list)


class ConnectivityPreviewResponse(BaseModel):
    """Generated test blueprint before running live connectivity validation."""
    project_id: str
    project_name: str
    ipc_ready: bool
    devices_ready: bool
    links_ready: bool
    total_tests: int
    categories: List[str]
    tests: List[ConnectivityTestItem]
    matrix: ConnectivityMatrix
    warnings: List[str] = Field(default_factory=list)


class ConnectivityRunRequest(BaseModel):
    """Options for executing live network validation tests."""
    test_ids: Optional[List[str]] = Field(None, description="Subset of test IDs to run; runs all planned tests if omitted")
    categories: Optional[List[str]] = Field(None, description="Subset of categories to run (e.g. ['default_gateway', 'server_reachability'])")
    retry_failed_only: bool = Field(False, description="Only rerun tests that previously failed or timed out")
    include_traceroute: bool = Field(True, description="Execute traceroute diagnostics on inter-subnet paths")
    timeout_per_test_sec: float = Field(8.0, description="Maximum wait time in seconds per connectivity test")


class ConnectivityStatusResponse(BaseModel):
    """Live execution status, results, and diagnostics of network validation."""
    project_id: str
    run_id: str
    status: str = Field(..., description="'idle', 'running', 'completed', 'partial', 'failed', 'cancelled'")
    total_tests: int
    passed_count: int
    failed_count: int
    timeout_count: int
    unsupported_count: int
    pass_rate_percent: float = 0.0
    tests: List[ConnectivityTestItem]
    matrix: ConnectivityMatrix
    device_diagnostics: List[DeviceDiagnosticInfo]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: float = 0.0
    message: str


class ConnectivityCancelResponse(BaseModel):
    """Response returned upon cancelling an ongoing connectivity test run."""
    success: bool
    message: str




