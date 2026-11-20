"""Pydantic schemas for Cisco Packet Tracer integration bridge."""
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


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
