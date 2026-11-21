"""High-level cable and link creation orchestrator for Cisco Packet Tracer 9.0.0."""
import time
from typing import Optional, List, Dict, Set
from sqlalchemy.orm import Session
from app.models.project import Project
from app.schemas.untm import UNTMTopology, ConnectionModel, DeviceModel
from app.schemas.packet_tracer import (
    PTMPLinkBuildItem,
    PTMPLinkBuildPreviewResponse,
    PTMPLinkBuildRequest,
    PTMPLinkBuildStatusResponse,
    PTMPLinkBuildCancelResponse,
)
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient
from app.integrations.packet_tracer.cable_mapping import resolve_cable_type
from app.integrations.packet_tracer.interface_mapping import resolve_interface_for_device
from app.integrations.packet_tracer.connection_tracker import connection_tracker, PacketTracerConnectionTracker
from app.core.logging import logger


class PacketTracerLinkBuilder:
    """Orchestrates translating UNTM connections into physical links in Cisco Packet Tracer."""

    def __init__(
        self,
        ipc_client: PTMPClient,
        tracker: Optional[PacketTracerConnectionTracker] = None,
    ):
        self.ipc_client = ipc_client
        self.workspace = PacketTracerWorkspaceClient(client=self.ipc_client)
        self.tracker = tracker or connection_tracker

    def preview_build(
        self,
        project_id: str,
        db: Session,
    ) -> PTMPLinkBuildPreviewResponse:
        """Analyze a project's connections and map them to physical Packet Tracer cables and ports."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project with ID '{project_id}' not found.")

        if not project.topology_data or not project.topology_data.get("connections"):
            return PTMPLinkBuildPreviewResponse(
                project_id=project.id,
                project_name=project.name,
                total_links=0,
                ipc_ready=self.ipc_client.is_ipc_ready,
                devices_ready=True,
                links=[],
                warnings=["Project topology has no connection items."],
            )

        topo_data = project.topology_data
        devices_list = topo_data.get("devices", [])
        connections_list = topo_data.get("connections", [])
        meta = topo_data.get("metadata", {})
        build_meta = meta.get("packet_tracer_build", {})
        pt_device_mappings = build_meta.get("mappings", {})

        # Build device lookup table
        device_lookup: Dict[str, Dict[str, Any]] = {}
        for dev in devices_list:
            dev_id = dev.get("id")
            d_meta = dev.get("metadata", {})
            # Determine mapped Packet Tracer name: preference order:
            # 1. Device metadata 'pt_final_name'
            # 2. Build metadata 'mappings' -> 'pt_final_name'
            # 3. Device hostname or name
            pt_name = (
                d_meta.get("pt_final_name")
                or pt_device_mappings.get(dev_id, {}).get("pt_final_name")
                or dev.get("hostname")
                or dev.get("name")
                or dev_id
            )
            pt_model = (
                d_meta.get("pt_model")
                or pt_device_mappings.get(dev_id, {}).get("pt_model")
                or dev.get("model")
                or "2911"
            )
            device_lookup[dev_id] = {
                "pt_name": pt_name,
                "pt_model": pt_model,
                "role": dev.get("device_role") or "unknown",
            }

        # Check whether devices are ready
        devices_ready = bool(pt_device_mappings) or any(
            d.get("metadata", {}).get("pt_build_status") == "success" for d in devices_list
        )

        global_warnings: List[str] = []
        if not devices_ready:
            global_warnings.append(
                "Task 08 device mappings not found. Devices should be built in Packet Tracer before links are created."
            )

        # Track allocated ports per device to prevent assigning one port to multiple links
        allocated_ports: Dict[str, Set[str]] = {dev_id: set() for dev_id in device_lookup}

        build_items: List[PTMPLinkBuildItem] = []

        for conn in connections_list:
            conn_id = conn.get("id") or f"conn_{len(build_items)}"
            src_id = conn.get("source_device_id")
            dst_id = conn.get("destination_device_id") or conn.get("target_device_id")
            src_intf = conn.get("source_interface") or "eth0"
            dst_intf = conn.get("destination_interface") or conn.get("target_interface") or "eth0"
            link_type = conn.get("link_type")

            item_warnings: List[str] = []

            if src_id not in device_lookup:
                item_warnings.append(f"Source device '{src_id}' not found in project devices.")
                src_name = "unknown"
                src_model = "unknown"
                src_role = "unknown"
            else:
                src_info = device_lookup[src_id]
                src_name = src_info["pt_name"]
                src_model = src_info["pt_model"]
                src_role = src_info["role"]

            if dst_id not in device_lookup:
                item_warnings.append(f"Destination device '{dst_id}' not found in project devices.")
                dst_name = "unknown"
                dst_model = "unknown"
                dst_role = "unknown"
            else:
                dst_info = device_lookup[dst_id]
                dst_name = dst_info["pt_name"]
                dst_model = dst_info["pt_model"]
                dst_role = dst_info["role"]

            # Map source interface
            src_allocated = allocated_ports.get(src_id, set())
            resolved_src_port, src_warn = resolve_interface_for_device(
                requested_intf=src_intf,
                device_name=src_name,
                device_model=src_model,
                allocated_ports=src_allocated,
            )
            if src_warn:
                item_warnings.append(src_warn)
            if resolved_src_port:
                src_allocated.add(resolved_src_port)
            else:
                resolved_src_port = src_intf

            # Map destination interface
            dst_allocated = allocated_ports.get(dst_id, set())
            resolved_dst_port, dst_warn = resolve_interface_for_device(
                requested_intf=dst_intf,
                device_name=dst_name,
                device_model=dst_model,
                allocated_ports=dst_allocated,
            )
            if dst_warn:
                item_warnings.append(dst_warn)
            if resolved_dst_port:
                dst_allocated.add(resolved_dst_port)
            else:
                resolved_dst_port = dst_intf

            # Resolve cable type
            conn_type_id, cable_label, cable_warn = resolve_cable_type(
                link_type=link_type,
                src_role=src_role,
                dst_role=dst_role,
            )
            if cable_warn:
                item_warnings.append(cable_warn)

            build_items.append(
                PTMPLinkBuildItem(
                    untm_connection_id=conn_id,
                    source_untm_device_id=src_id or "",
                    source_dev_name=src_name,
                    source_port=resolved_src_port,
                    dest_untm_device_id=dst_id or "",
                    dest_dev_name=dst_name,
                    dest_port=resolved_dst_port,
                    cable_type=cable_label,
                    connect_type_id=conn_type_id,
                    status="pending",
                    warnings=item_warnings,
                )
            )

        return PTMPLinkBuildPreviewResponse(
            project_id=project.id,
            project_name=project.name,
            total_links=len(build_items),
            ipc_ready=self.ipc_client.is_ipc_ready,
            devices_ready=devices_ready,
            links=build_items,
            warnings=global_warnings,
        )

    def execute_build(
        self,
        project_id: str,
        req: PTMPLinkBuildRequest,
        db: Session,
    ) -> PTMPLinkBuildStatusResponse:
        """Create physical links on the live Packet Tracer canvas."""
        # 1. Require genuine authenticated session
        if not self.ipc_client.is_ipc_ready:
            err_msg = (
                "Cannot build links: PTMP IPC session is not IPC_READY. "
                "Ensure Cisco Packet Tracer 9.0.0 is running, ExApp is registered, "
                "and IPC handshake has been connected."
            )
            logger.error(err_msg)
            raise PTMPError(err_msg)

        # 2. Generate and filter link items
        preview = self.preview_build(project_id, db)
        target_items = preview.links

        if not target_items:
            raise ValueError("No connections found to build in this project.")

        # Check existing build status for retries
        current_status = self.tracker.get_status(project_id, db=db)
        existing_status_map = {d.untm_connection_id: d.status for d in current_status.links}

        if req.retry_failed_only:
            target_items = [
                item for item in target_items
                if existing_status_map.get(item.untm_connection_id) in ("failed", "skipped", "pending")
            ]
            if not target_items:
                return self.tracker.get_status(project_id, db=db)

        if req.link_ids:
            link_set = set(req.link_ids)
            target_items = [item for item in target_items if item.untm_connection_id in link_set]

        if not target_items:
            raise ValueError("No links selected or eligible for building.")

        # 3. Initialize tracking state
        self.tracker.init_build(project_id, target_items)
        logger.info(f"Starting Packet Tracer link build for project {project_id} ({len(target_items)} links)...")

        # 4. Sequentially create links
        for item in target_items:
            # Check cancellation token
            if self.tracker.is_cancelled(project_id):
                logger.info(f"Link build cancelled by user before creating link {item.untm_connection_id}.")
                self.tracker.update_link_status(
                    project_id=project_id,
                    untm_connection_id=item.untm_connection_id,
                    status="skipped",
                    error_message="Build cancelled by operator.",
                )
                continue

            self.tracker.update_link_status(
                project_id=project_id,
                untm_connection_id=item.untm_connection_id,
                status="creating",
            )

            try:
                # Create link in Logical Workspace
                success = self.workspace.create_link(
                    src_dev=item.source_dev_name,
                    src_port=item.source_port,
                    dst_dev=item.dest_dev_name,
                    dst_port=item.dest_port,
                    connect_type=item.connect_type_id,
                )

                if success:
                    self.tracker.update_link_status(
                        project_id=project_id,
                        untm_connection_id=item.untm_connection_id,
                        status="success",
                    )
                    logger.info(
                        f"Created link '{item.source_dev_name}':{item.source_port} <--> "
                        f"'{item.dest_dev_name}':{item.dest_port} ({item.cable_type})"
                    )
                else:
                    err_msg = (
                        f"Packet Tracer rejected link creation between '{item.source_dev_name}':{item.source_port} "
                        f"and '{item.dest_dev_name}':{item.dest_port}. Check port availability."
                    )
                    self.tracker.update_link_status(
                        project_id=project_id,
                        untm_connection_id=item.untm_connection_id,
                        status="failed",
                        error_message=err_msg,
                    )

                time.sleep(0.05)
            except Exception as e:
                logger.error(f"Error creating link {item.untm_connection_id}: {e}")
                self.tracker.update_link_status(
                    project_id=project_id,
                    untm_connection_id=item.untm_connection_id,
                    status="failed",
                    error_message=str(e),
                )

        # 5. Finalize build and persist
        final_status = self.tracker.complete_build(project_id=project_id, db=db)
        logger.info(
            f"Finished Packet Tracer link build for project {project_id}: "
            f"{final_status.created_count}/{final_status.total_links} links created, "
            f"{final_status.failed_count} failed."
        )
        return final_status

    def cancel_build(self, project_id: str) -> PTMPLinkBuildCancelResponse:
        """Cancel an in-progress link build task."""
        cancelled = self.tracker.request_cancellation(project_id)
        if cancelled:
            return PTMPLinkBuildCancelResponse(
                success=True,
                message="Link build cancellation requested. Active task will cease immediately.",
            )
        return PTMPLinkBuildCancelResponse(
            success=False,
            message="No active link building task found to cancel.",
        )

