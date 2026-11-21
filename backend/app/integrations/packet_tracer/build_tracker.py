"""Build tracking, cancellation, and mapping persistence engine for Packet Tracer device creation."""
import threading
import uuid
from typing import Dict, Optional, List
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models.project import Project
from app.core.logging import logger
from app.schemas.packet_tracer import (
    PTMPDeviceBuildItem,
    PTMPDeviceBuildStatusResponse,
)


class PacketTracerBuildTracker:
    """Thread-safe tracker for in-progress and completed device builds."""

    def __init__(self):
        self._builds: Dict[str, PTMPDeviceBuildStatusResponse] = {}
        self._cancellation_tokens: Dict[str, bool] = {}
        self._lock = threading.Lock()

    def get_status(self, project_id: str, db: Optional[Session] = None) -> PTMPDeviceBuildStatusResponse:
        """Retrieve the current build status for a project."""
        with self._lock:
            if project_id in self._builds:
                return self._builds[project_id]

        # If not in active memory, check if project has a persisted build record
        if db is not None:
            persisted = self._load_persisted_status(project_id, db)
            if persisted:
                with self._lock:
                    self._builds[project_id] = persisted
                return persisted

        # Default idle status
        return PTMPDeviceBuildStatusResponse(
            project_id=project_id,
            build_id="none",
            status="idle",
            total_devices=0,
            created_count=0,
            failed_count=0,
            skipped_count=0,
            devices=[],
            message="No build has been performed yet for this project.",
        )

    def init_build(
        self,
        project_id: str,
        devices: List[PTMPDeviceBuildItem],
    ) -> PTMPDeviceBuildStatusResponse:
        """Initialize a new building session for a project."""
        with self._lock:
            build_id = str(uuid.uuid4())
            self._cancellation_tokens[project_id] = False
            status = PTMPDeviceBuildStatusResponse(
                project_id=project_id,
                build_id=build_id,
                status="building",
                total_devices=len(devices),
                created_count=0,
                failed_count=0,
                skipped_count=0,
                devices=devices,
                started_at=datetime.now(timezone.utc),
                message="Build in progress...",
            )
            self._builds[project_id] = status
            return status

    def update_device_status(
        self,
        project_id: str,
        untm_device_id: str,
        status: str,
        pt_assigned_name: Optional[str] = None,
        pt_final_name: Optional[str] = None,
        error_message: Optional[str] = None,
    ):
        """Update creation outcome for an individual device."""
        with self._lock:
            if project_id not in self._builds:
                return
            b = self._builds[project_id]
            for item in b.devices:
                if item.untm_device_id == untm_device_id:
                    item.status = status
                    if pt_assigned_name:
                        item.pt_assigned_name = pt_assigned_name
                    if pt_final_name:
                        item.pt_final_name = pt_final_name
                    if error_message:
                        item.error_message = error_message
                    if status == "success":
                        item.created_at = datetime.now(timezone.utc)
                    break

            # Recalculate totals
            b.created_count = sum(1 for d in b.devices if d.status == "success")
            b.failed_count = sum(1 for d in b.devices if d.status == "failed")
            b.skipped_count = sum(1 for d in b.devices if d.status == "skipped")

    def complete_build(
        self,
        project_id: str,
        final_message: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> PTMPDeviceBuildStatusResponse:
        """Finalize build state and persist mapping into database."""
        with self._lock:
            if project_id not in self._builds:
                return self.get_status(project_id)

            b = self._builds[project_id]
            b.completed_at = datetime.now(timezone.utc)

            is_cancelled = self._cancellation_tokens.get(project_id, False)

            if is_cancelled:
                b.status = "cancelled"
                b.message = final_message or "Build was cancelled by operator."
            elif b.failed_count == 0 and b.created_count > 0:
                b.status = "completed"
                b.message = final_message or f"All {b.created_count} devices successfully created in Packet Tracer."
            elif b.created_count > 0:
                b.status = "partial"
                b.message = final_message or f"Partially completed: {b.created_count} created, {b.failed_count} failed."
            else:
                b.status = "failed"
                b.message = final_message or "Build failed: no devices could be created."

            # Clean token
            self._cancellation_tokens.pop(project_id, None)

        # Persist into DB
        if db is not None:
            self._persist_build_to_project(b, db)

        return b

    def request_cancellation(self, project_id: str) -> bool:
        """Set cancellation flag for an active build."""
        with self._lock:
            if project_id in self._builds and self._builds[project_id].status == "building":
                self._cancellation_tokens[project_id] = True
                logger.info(f"Cancellation requested for project {project_id} build.")
                return True
            return False

    def is_cancelled(self, project_id: str) -> bool:
        """Check if an active build has received a cancellation request."""
        with self._lock:
            return self._cancellation_tokens.get(project_id, False)

    def _persist_build_to_project(self, status: PTMPDeviceBuildStatusResponse, db: Session):
        """Save UNTM-to-Packet-Tracer device mappings directly to project topology metadata."""
        try:
            proj = db.query(Project).filter(Project.id == status.project_id).first()
            if not proj or not proj.topology_data:
                return

            topo = dict(proj.topology_data)
            meta = dict(topo.get("metadata", {}))

            # Store build summary
            meta["packet_tracer_build"] = {
                "build_id": status.build_id,
                "status": status.status,
                "created_count": status.created_count,
                "failed_count": status.failed_count,
                "total_devices": status.total_devices,
                "completed_at": status.completed_at.isoformat() if status.completed_at else None,
                "mappings": {
                    d.untm_device_id: {
                        "pt_assigned_name": d.pt_assigned_name,
                        "pt_final_name": d.pt_final_name,
                        "pt_model": d.pt_model_name,
                        "pt_device_type": d.pt_device_type,
                        "x": d.x,
                        "y": d.y,
                        "status": d.status,
                    }
                    for d in status.devices
                },
            }
            topo["metadata"] = meta

            # Update individual device items
            mapping_lookup = {d.untm_device_id: d for d in status.devices}
            devices_list = topo.get("devices", [])
            for dev in devices_list:
                dev_id = dev.get("id")
                if dev_id in mapping_lookup:
                    item = mapping_lookup[dev_id]
                    d_meta = dict(dev.get("metadata", {}))
                    d_meta["pt_assigned_name"] = item.pt_assigned_name
                    d_meta["pt_final_name"] = item.pt_final_name
                    d_meta["pt_model"] = item.pt_model_name
                    d_meta["pt_build_status"] = item.status
                    dev["metadata"] = d_meta

            topo["devices"] = devices_list
            proj.topology_data = topo
            db.commit()
            logger.info(f"Persisted Packet Tracer build mappings for project {status.project_id}.")
        except Exception as e:
            logger.error(f"Failed to persist build mappings to project database: {e}")
            db.rollback()

    def _load_persisted_status(self, project_id: str, db: Session) -> Optional[PTMPDeviceBuildStatusResponse]:
        """Reconstruct previous build status from persisted project metadata if available."""
        try:
            proj = db.query(Project).filter(Project.id == project_id).first()
            if not proj or not proj.topology_data:
                return None

            topo = proj.topology_data
            meta = topo.get("metadata", {})
            build_info = meta.get("packet_tracer_build")
            if not build_info:
                return None

            mappings = build_info.get("mappings", {})
            device_items: List[PTMPDeviceBuildItem] = []

            for dev in topo.get("devices", []):
                dev_id = dev.get("id", "")
                m = mappings.get(dev_id, {})
                device_items.append(
                    PTMPDeviceBuildItem(
                        untm_device_id=dev_id,
                        untm_hostname=dev.get("hostname") or dev.get("name") or dev_id,
                        untm_role=str(dev.get("device_role") or "unknown"),
                        pt_device_type=m.get("pt_device_type", 0),
                        pt_device_type_name="ROUTER",
                        pt_model_name=m.get("pt_model", "2911"),
                        x=m.get("x", 150.0),
                        y=m.get("y", 150.0),
                        status=m.get("status", "pending"),
                        pt_assigned_name=m.get("pt_assigned_name"),
                        pt_final_name=m.get("pt_final_name"),
                    )
                )

            return PTMPDeviceBuildStatusResponse(
                project_id=project_id,
                build_id=build_info.get("build_id", "persisted"),
                status=build_info.get("status", "completed"),
                total_devices=build_info.get("total_devices", len(device_items)),
                created_count=build_info.get("created_count", 0),
                failed_count=build_info.get("failed_count", 0),
                skipped_count=0,
                devices=device_items,
                message="Loaded persisted build history from project metadata.",
            )
        except Exception as e:
            logger.debug(f"Could not load persisted build status: {e}")
            return None


# Global singleton tracker instance
build_tracker = PacketTracerBuildTracker()
