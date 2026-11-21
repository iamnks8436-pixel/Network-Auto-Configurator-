"""High-level device creation orchestrator for Cisco Packet Tracer 9.0.0."""
import time
from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.project import Project
from app.schemas.untm import UNTMTopology, DeviceModel
from app.schemas.packet_tracer import (
    PTMPDeviceBuildItem,
    PTMPDeviceBuildPreviewResponse,
    PTMPDeviceBuildRequest,
    PTMPDeviceBuildStatusResponse,
    PTMPDeviceBuildCancelResponse,
)
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient
from app.integrations.packet_tracer.mapping import map_untm_device_to_pt, sanitize_packet_tracer_name
from app.integrations.packet_tracer.placement import calculate_device_placements
from app.integrations.packet_tracer.build_tracker import build_tracker, PacketTracerBuildTracker
from app.core.logging import logger


class PacketTracerDeviceBuilder:
    """Orchestrates translating UNTM topologies into live Packet Tracer devices."""

    def __init__(
        self,
        ipc_client: PTMPClient,
        tracker: Optional[PacketTracerBuildTracker] = None,
    ):
        self.ipc_client = ipc_client
        self.workspace = PacketTracerWorkspaceClient(client=self.ipc_client)
        self.tracker = tracker or build_tracker

    def preview_build(
        self,
        project_id: str,
        db: Session,
    ) -> PTMPDeviceBuildPreviewResponse:
        """Analyze a project's UNTM topology and generate a device creation plan."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project with ID '{project_id}' not found.")

        if not project.topology_data or not project.topology_data.get("devices"):
            raise ValueError(f"Project '{project.name}' has no devices in its topology data.")

        # Validate against UNTM schema
        try:
            topology = UNTMTopology(**project.topology_data)
        except Exception as e:
            logger.warning(f"Project topology schema validation warning: {e}")
            # Fall back to raw device parsing
            topology = UNTMTopology(
                devices=[DeviceModel(**d) for d in project.topology_data.get("devices", [])],
                connections=[],
            )

        devices = topology.devices
        placements = calculate_device_placements(devices)
        build_items: List[PTMPDeviceBuildItem] = []
        warnings: List[str] = []

        if not self.ipc_client.is_ipc_ready:
            warnings.append(
                "PTMP session is not currently IPC_READY. "
                "Ensure Cisco Packet Tracer 9.0.0 is running and authenticated before initiating build."
            )

        for dev in devices:
            pt_type, pt_model, pt_label, warn = map_untm_device_to_pt(dev)
            if warn:
                warnings.append(warn)

            x, y = placements.get(dev.id, (200.0, 200.0))

            build_items.append(
                PTMPDeviceBuildItem(
                    untm_device_id=dev.id,
                    untm_hostname=dev.hostname or dev.name or dev.id,
                    untm_role=dev.device_role.value if hasattr(dev.device_role, "value") else str(dev.device_role),
                    pt_device_type=pt_type,
                    pt_device_type_name=pt_label,
                    pt_model_name=pt_model,
                    x=x,
                    y=y,
                    status="pending",
                )
            )

        return PTMPDeviceBuildPreviewResponse(
            project_id=project.id,
            project_name=project.name,
            total_devices=len(build_items),
            ipc_ready=self.ipc_client.is_ipc_ready,
            devices=build_items,
            warnings=warnings,
        )

    def execute_build(
        self,
        project_id: str,
        req: PTMPDeviceBuildRequest,
        db: Session,
    ) -> PTMPDeviceBuildStatusResponse:
        """Execute device creation on the active running Packet Tracer canvas."""
        # 1. Require genuine authenticated session
        if not self.ipc_client.is_ipc_ready:
            err_msg = (
                "Cannot build devices: PTMP IPC session is not IPC_READY. "
                "Ensure Cisco Packet Tracer 9.0.0 is running, ExApp is registered, "
                "and IPC handshake has been connected."
            )
            logger.error(err_msg)
            raise PTMPError(err_msg)

        # 2. Generate and filter build items
        preview = self.preview_build(project_id, db)
        target_items = preview.devices

        # Check existing build status for retries
        current_status = self.tracker.get_status(project_id, db=db)
        existing_status_map = {d.untm_device_id: d.status for d in current_status.devices}

        if req.retry_failed_only:
            target_items = [
                item for item in target_items
                if existing_status_map.get(item.untm_device_id) in ("failed", "skipped", "pending")
            ]
            if not target_items:
                return self.tracker.get_status(project_id, db=db)

        if req.device_ids:
            device_set = set(req.device_ids)
            target_items = [item for item in target_items if item.untm_device_id in device_set]

        if not target_items:
            raise ValueError("No devices selected or eligible for building.")

        # 3. Initialize tracking state
        self.tracker.init_build(project_id, target_items)
        logger.info(f"Starting Packet Tracer device build for project {project_id} ({len(target_items)} devices)...")

        # 4. Iterate through devices and create sequentially
        for item in target_items:
            # Check cancellation token
            if self.tracker.is_cancelled(project_id):
                logger.info(f"Build cancelled by user before creating device {item.untm_hostname}.")
                self.tracker.update_device_status(
                    project_id=project_id,
                    untm_device_id=item.untm_device_id,
                    status="skipped",
                    error_message="Build cancelled by operator.",
                )
                continue

            self.tracker.update_device_status(
                project_id=project_id,
                untm_device_id=item.untm_device_id,
                status="creating",
            )

            try:
                # Add device to Logical Workspace
                assigned_name = self.workspace.add_device(
                    device_type=item.pt_device_type,
                    model=item.pt_model_name,
                    x=item.x,
                    y=item.y,
                )

                final_name = assigned_name
                # Rename if auto_rename is True
                if req.auto_rename and item.untm_hostname and item.untm_hostname != assigned_name:
                    clean_name = sanitize_packet_tracer_name(item.untm_hostname)
                    rename_ok = self.workspace.rename_device(
                        old_name=assigned_name,
                        new_name=clean_name,
                    )
                    if rename_ok:
                        final_name = clean_name

                self.tracker.update_device_status(
                    project_id=project_id,
                    untm_device_id=item.untm_device_id,
                    status="success",
                    pt_assigned_name=assigned_name,
                    pt_final_name=final_name,
                )
                logger.info(
                    f"Created device {item.untm_device_id} -> '{final_name}' ({item.pt_model_name}) "
                    f"at ({item.x}, {item.y})"
                )

                # Minor throttle to prevent socket flooding
                time.sleep(0.05)

            except Exception as e:
                err_text = str(e)
                logger.error(f"Failed to create device {item.untm_hostname}: {err_text}")
                self.tracker.update_device_status(
                    project_id=project_id,
                    untm_device_id=item.untm_device_id,
                    status="failed",
                    error_message=err_text,
                )

        # 5. Finalize build state and persist mappings
        final_status = self.tracker.complete_build(project_id, db=db)
        return final_status

    def cancel_build(self, project_id: str) -> PTMPDeviceBuildCancelResponse:
        """Cancel an ongoing device build."""
        cancelled = self.tracker.request_cancellation(project_id)
        if cancelled:
            return PTMPDeviceBuildCancelResponse(
                success=True,
                message=f"Cancellation requested for project {project_id} build.",
            )
        return PTMPDeviceBuildCancelResponse(
            success=False,
            message="No active building task found to cancel.",
        )
