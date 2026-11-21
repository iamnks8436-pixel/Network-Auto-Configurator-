"""Cisco Packet Tracer 9.0.0 integration bridge orchestrator."""
from typing import Optional, List
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.integrations.packet_tracer.detector import PacketTracerDetector
from app.integrations.packet_tracer.process_manager import PacketTracerProcessManager
from app.integrations.packet_tracer.device_catalog import PacketTracerDeviceCatalog
from app.integrations.packet_tracer.registration import PacketTracerRegistrationManager
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient
from app.integrations.packet_tracer.device_builder import PacketTracerDeviceBuilder
from app.integrations.packet_tracer.build_tracker import build_tracker
from app.integrations.packet_tracer.link_builder import PacketTracerLinkBuilder
from app.integrations.packet_tracer.connection_tracker import connection_tracker
from app.integrations.packet_tracer.configuration_executor import PacketTracerConfigurationExecutor
from app.integrations.packet_tracer.configuration_tracker import configuration_tracker
from app.integrations.packet_tracer.connectivity_executor import PacketTracerConnectivityExecutor
from app.integrations.packet_tracer.connectivity_tracker import connectivity_tracker
from app.schemas.packet_tracer import (
    PacketTracerStatusResponse,
    PacketTracerLaunchRequest,
    PacketTracerLaunchResponse,
    PacketTracerTerminateRequest,
    PacketTracerTerminateResponse,
    PacketTracerCatalogResponse,
    PTMPIpcConnectRequest,
    PTMPIpcStatusResponse,
    PTMPIpcDisconnectResponse,
    PTMPRegistrationStatusResponse,
    PTMPRegistrationGenerateRequest,
    PTMPDeviceBuildPreviewResponse,
    PTMPDeviceBuildRequest,
    PTMPDeviceBuildStatusResponse,
    PTMPDeviceBuildCancelResponse,
    PTMPLinkBuildPreviewResponse,
    PTMPLinkBuildRequest,
    PTMPLinkBuildStatusResponse,
    PTMPLinkBuildCancelResponse,
    PTMPConfigPreviewResponse,
    PTMPConfigApplyRequest,
    PTMPConfigStatusResponse,
    PTMPConfigCancelResponse,
    ConnectivityPreviewResponse,
    ConnectivityRunRequest,
    ConnectivityStatusResponse,
    ConnectivityCancelResponse,
)


class PacketTracerBridge:
    """Core local bridge connecting NAC to Cisco Packet Tracer."""

    def __init__(
        self,
        executable_path: Optional[str] = None,
        default_ipc_port: Optional[int] = None,
    ):
        self.executable_path = executable_path or settings.PACKET_TRACER_PATH
        self.default_ipc_port = default_ipc_port or settings.PACKET_TRACER_IPC_PORT
        self.detector = PacketTracerDetector(preferred_path=self.executable_path)
        self.process_manager = PacketTracerProcessManager()
        self.catalog = PacketTracerDeviceCatalog()
        self.registration_manager = PacketTracerRegistrationManager(detector=self.detector)
        self.ipc_client = PTMPClient(host="127.0.0.1", port=self.default_ipc_port)
        self.workspace = PacketTracerWorkspaceClient(self.ipc_client)
        self.device_builder = PacketTracerDeviceBuilder(ipc_client=self.ipc_client, tracker=build_tracker)
        self.link_builder = PacketTracerLinkBuilder(ipc_client=self.ipc_client, tracker=connection_tracker)
        self.configuration_executor = PacketTracerConfigurationExecutor(ipc_client=self.ipc_client, tracker=configuration_tracker)
        self.connectivity_executor = PacketTracerConnectivityExecutor(ipc_client=self.ipc_client, tracker=connectivity_tracker)


    def get_status(self) -> PacketTracerStatusResponse:
        """Query aggregate health, installation validity, and running processes."""
        installation = self.detector.detect()
        process = self.process_manager.get_process_status(ipc_port=self.default_ipc_port)

        # Determine overall bridge status label
        if not installation.found or not installation.is_valid:
            status_label = "not_found"
        elif process.is_running:
            status_label = "running"
        else:
            status_label = "ready"

        return PacketTracerStatusResponse(
            status=status_label,
            bridge_service="cisco-packet-tracer-bridge",
            installation=installation,
            process=process,
            default_configured_path=self.executable_path,
            timestamp=datetime.now(timezone.utc),
        )

    def launch(self, req: PacketTracerLaunchRequest) -> PacketTracerLaunchResponse:
        """Safely launch a Packet Tracer instance."""
        installation = self.detector.detect()
        if not installation.found or not installation.is_valid or not installation.path:
            msg = (
                f"Packet Tracer installation not found or invalid at '{self.executable_path}'. "
                f"Ensure Cisco Packet Tracer 9.0.0 is installed."
            )
            logger.error(msg)
            return PacketTracerLaunchResponse(
                success=False,
                pid=None,
                message=msg,
                ipc_port=req.ipc_port or self.default_ipc_port,
                launch_time=datetime.now(timezone.utc),
            )

        port = req.ipc_port or self.default_ipc_port
        timeout = req.timeout_seconds or settings.PACKET_TRACER_LAUNCH_TIMEOUT

        success, pid, message = self.process_manager.launch(
            executable_path=installation.path,
            target_file=req.target_file,
            ipc_port=port,
            no_gui=req.no_gui,
            timeout_seconds=timeout,
        )

        return PacketTracerLaunchResponse(
            success=success,
            pid=pid,
            message=message,
            ipc_port=port,
            launch_time=datetime.now(timezone.utc),
        )

    def terminate(self, req: PacketTracerTerminateRequest) -> PacketTracerTerminateResponse:
        """Safely terminate a Packet Tracer instance."""
        success, pids, message = self.process_manager.terminate(
            pid=req.pid,
            force=req.force,
        )
        return PacketTracerTerminateResponse(
            success=success,
            terminated_pids=pids,
            message=message,
        )

    def get_catalog(self) -> PacketTracerCatalogResponse:
        """Return supported Packet Tracer devices and links."""
        return self.catalog.get_catalog_response()

    def get_ipc_status(self) -> PTMPIpcStatusResponse:
        """Return real-time state of the PTMP IPC session."""
        info = self.ipc_client.get_session_info()
        return PTMPIpcStatusResponse(**info)

    def connect_ipc(self, req: PTMPIpcConnectRequest) -> PTMPIpcStatusResponse:
        """Attempt to initiate PTMP handshake with Packet Tracer."""
        self.ipc_client.connect(
            host=req.host,
            port=req.port,
            app_id=req.app_id,
            shared_secret=req.secret,
        )
        return self.get_ipc_status()

    def disconnect_ipc(self) -> PTMPIpcDisconnectResponse:
        """Safely terminate the PTMP IPC session."""
        self.ipc_client.disconnect(reason="Client disconnected via API")
        return PTMPIpcDisconnectResponse(
            success=True,
            message="PTMP IPC session successfully disconnected",
        )

    def get_registration_status(self) -> PTMPRegistrationStatusResponse:
        """Query status of Cisco Packet Tracer ExApp metadata and registration."""
        info = self.registration_manager.get_registration_status()
        return PTMPRegistrationStatusResponse(**info)

    def generate_registration(self, req: PTMPRegistrationGenerateRequest) -> PTMPRegistrationStatusResponse:
        """Generate PKCS #12 certificate and sign ExApp metadata using meta.exe."""
        info = self.registration_manager.generate_registration(
            app_id=req.app_id,
            shared_secret=req.shared_secret,
            app_name=req.app_name,
            version=req.version,
            pt_version=req.pt_version,
        )
        return PTMPRegistrationStatusResponse(**info)

    def preview_device_build(self, project_id: str, db: Session) -> PTMPDeviceBuildPreviewResponse:
        """Preview Packet Tracer device creation plan for a project."""
        return self.device_builder.preview_build(project_id=project_id, db=db)

    def execute_device_build(
        self,
        project_id: str,
        req: PTMPDeviceBuildRequest,
        db: Session,
    ) -> PTMPDeviceBuildStatusResponse:
        """Execute device creation for a project in Packet Tracer."""
        return self.device_builder.execute_build(project_id=project_id, req=req, db=db)

    def get_device_build_status(self, project_id: str, db: Session) -> PTMPDeviceBuildStatusResponse:
        """Retrieve device build status and mappings for a project."""
        return self.device_builder.tracker.get_status(project_id=project_id, db=db)

    def cancel_device_build(self, project_id: str) -> PTMPDeviceBuildCancelResponse:
        """Request cancellation of an active device build."""
        return self.device_builder.cancel_build(project_id=project_id)

    def preview_link_build(self, project_id: str, db: Session) -> PTMPLinkBuildPreviewResponse:
        """Preview Packet Tracer cable and link creation plan for a project."""
        return self.link_builder.preview_build(project_id=project_id, db=db)

    def execute_link_build(
        self,
        project_id: str,
        req: PTMPLinkBuildRequest,
        db: Session,
    ) -> PTMPLinkBuildStatusResponse:
        """Execute cable and link creation for a project in Packet Tracer."""
        return self.link_builder.execute_build(project_id=project_id, req=req, db=db)

    def get_link_build_status(self, project_id: str, db: Session) -> PTMPLinkBuildStatusResponse:
        """Retrieve link build status and mappings for a project."""
        return self.link_builder.tracker.get_status(project_id=project_id, db=db)

    def cancel_link_build(self, project_id: str) -> PTMPLinkBuildCancelResponse:
        """Request cancellation of an active link build."""
        return self.link_builder.cancel_build(project_id=project_id)

    def preview_configuration(
        self,
        project_id: str,
        db: Session,
        generate_missing_addressing: bool = True,
        save_to_startup: bool = True,
    ) -> PTMPConfigPreviewResponse:
        """Generate network configuration preview for a project."""
        return self.configuration_executor.preview_configuration(
            project_id=project_id,
            db=db,
            generate_missing_addressing=generate_missing_addressing,
            save_to_startup=save_to_startup,
        )

    def apply_configuration(
        self,
        project_id: str,
        req: PTMPConfigApplyRequest,
        db: Session,
    ) -> PTMPConfigStatusResponse:
        """Apply network configuration to Packet Tracer devices."""
        return self.configuration_executor.execute_configuration(project_id=project_id, req=req, db=db)

    def get_configuration_status(self, project_id: str, db: Session) -> PTMPConfigStatusResponse:
        """Retrieve network configuration status and logs for a project."""
        return self.configuration_executor.tracker.get_status(project_id=project_id, db=db)

    def cancel_configuration(self, project_id: str) -> PTMPConfigCancelResponse:
        """Request cancellation of an active network configuration task."""
        success = self.configuration_executor.cancel_configuration(project_id=project_id)
        msg = "Cancellation requested." if success else "No active configuration task found to cancel."
        return PTMPConfigCancelResponse(success=success, message=msg)

    def preview_connectivity(
        self,
        project_id: str,
        db: Session,
        include_traceroute: bool = True,
    ) -> ConnectivityPreviewResponse:
        """Generate network validation and connectivity test plan for a project."""
        return self.connectivity_executor.preview_connectivity(
            project_id=project_id,
            db=db,
            include_traceroute=include_traceroute,
        )

    def run_connectivity(
        self,
        project_id: str,
        req: ConnectivityRunRequest,
        db: Session,
    ) -> ConnectivityStatusResponse:
        """Execute live network connectivity and validation tests in Packet Tracer."""
        return self.connectivity_executor.execute_connectivity(
            project_id=project_id,
            req=req,
            db=db,
        )

    def get_connectivity_status(self, project_id: str, db: Session) -> ConnectivityStatusResponse:
        """Retrieve live network connectivity test results, matrix, and diagnostics."""
        return self.connectivity_executor.tracker.get_status(project_id=project_id, db=db)

    def cancel_connectivity(self, project_id: str) -> ConnectivityCancelResponse:
        """Request cancellation of an active network validation run."""
        success = self.connectivity_executor.cancel_connectivity(project_id=project_id)
        msg = "Cancellation requested." if success else "No active connectivity test run found to cancel."
        return ConnectivityCancelResponse(success=success, message=msg)


# Global bridge singleton for reuse across endpoints
packet_tracer_bridge = PacketTracerBridge()

