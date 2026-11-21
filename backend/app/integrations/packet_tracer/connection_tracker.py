"""Thread-safe lifecycle and state tracker for Packet Tracer link and cable creation."""
import uuid
import threading
from datetime import datetime, timezone
from typing import Dict, Optional, List, Any
from sqlalchemy.orm import Session
from app.models.project import Project
from app.schemas.packet_tracer import (
    PTMPLinkBuildItem,
    PTMPLinkBuildStatusResponse,
)
from app.core.logging import logger


class PacketTracerConnectionTracker:
    """Tracks active and historical Packet Tracer cable and link creation tasks."""

    def __init__(self):
        self._lock = threading.Lock()
        self._builds: Dict[str, PTMPLinkBuildStatusResponse] = {}
        self._cancellation_tokens: Dict[str, bool] = {}

    def init_build(
        self,
        project_id: str,
        links: List[PTMPLinkBuildItem],
    ) -> PTMPLinkBuildStatusResponse:
        """Initialize a new link building session for a project."""
        with self._lock:
            build_id = str(uuid.uuid4())
            self._cancellation_tokens[project_id] = False
            status = PTMPLinkBuildStatusResponse(
                project_id=project_id,
                build_id=build_id,
                status="building",
                total_links=len(links),
                created_count=0,
                failed_count=0,
                skipped_count=0,
                links=links,
                started_at=datetime.now(timezone.utc),
                message="Link creation in progress...",
            )
            self._builds[project_id] = status
            return status

    def update_link_status(
        self,
        project_id: str,
        untm_connection_id: str,
        status: str,
        error_message: Optional[str] = None,
    ):
        """Update creation outcome for an individual link."""
        with self._lock:
            if project_id not in self._builds:
                return
            b = self._builds[project_id]
            for item in b.links:
                if item.untm_connection_id == untm_connection_id:
                    item.status = status
                    if error_message:
                        item.error_message = error_message
                    if status == "success":
                        item.created_at = datetime.now(timezone.utc)
                    break

            b.created_count = sum(1 for d in b.links if d.status == "success")
            b.failed_count = sum(1 for d in b.links if d.status == "failed")
            b.skipped_count = sum(1 for d in b.links if d.status == "skipped")

    def complete_build(
        self,
        project_id: str,
        final_message: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> PTMPLinkBuildStatusResponse:
        """Finalize build state and persist mapping into database."""
        with self._lock:
            if project_id not in self._builds:
                return self.get_status(project_id)

            b = self._builds[project_id]
            b.completed_at = datetime.now(timezone.utc)

            is_cancelled = self._cancellation_tokens.get(project_id, False)

            if is_cancelled:
                b.status = "cancelled"
                b.message = final_message or "Link build was cancelled by operator."
            elif b.failed_count == 0 and b.created_count > 0:
                b.status = "completed"
                b.message = final_message or f"All {b.created_count} links successfully created in Packet Tracer."
            elif b.created_count > 0:
                b.status = "partial"
                b.message = final_message or f"Partially completed: {b.created_count} created, {b.failed_count} failed."
            else:
                b.status = "failed"
                b.message = final_message or "Link build failed: no links could be created."

            self._cancellation_tokens.pop(project_id, None)

        if db is not None:
            self._persist_links_to_project(b, db)

        return b

    def request_cancellation(self, project_id: str) -> bool:
        """Set cancellation flag for an active link build."""
        with self._lock:
            if project_id in self._builds and self._builds[project_id].status == "building":
                self._cancellation_tokens[project_id] = True
                return True
            return False

    def is_cancelled(self, project_id: str) -> bool:
        with self._lock:
            return self._cancellation_tokens.get(project_id, False)

    def get_status(
        self,
        project_id: str,
        db: Optional[Session] = None,
    ) -> PTMPLinkBuildStatusResponse:
        """Return real-time or persisted build status for a project."""
        with self._lock:
            if project_id in self._builds:
                return self._builds[project_id]

        if db is not None:
            persisted = self._load_persisted_status(project_id, db)
            if persisted:
                with self._lock:
                    self._builds[project_id] = persisted
                return persisted

        return PTMPLinkBuildStatusResponse(
            project_id=project_id,
            build_id="none",
            status="idle",
            total_links=0,
            created_count=0,
            failed_count=0,
            skipped_count=0,
            links=[],
            message="No link build task has been executed for this project.",
        )

    def _persist_links_to_project(self, status: PTMPLinkBuildStatusResponse, db: Session):
        """Save link mappings into project topology_data metadata without mutating UNTM topology structure."""
        try:
            proj = db.query(Project).filter(Project.id == status.project_id).first()
            if not proj or not proj.topology_data:
                return

            topo = dict(proj.topology_data)
            meta = dict(topo.get("metadata", {}))

            links_record = {
                "build_id": status.build_id,
                "status": status.status,
                "total_links": status.total_links,
                "created_count": status.created_count,
                "failed_count": status.failed_count,
                "completed_at": status.completed_at.isoformat() if status.completed_at else None,
                "links": [item.model_dump(mode="json") for item in status.links],
                "mappings": {
                    item.untm_connection_id: {
                        "source_dev": item.source_dev_name,
                        "source_port": item.source_port,
                        "dest_dev": item.dest_dev_name,
                        "dest_port": item.dest_port,
                        "cable_type": item.cable_type,
                        "connect_type_id": item.connect_type_id,
                        "status": item.status,
                        "error_message": item.error_message,
                    }
                    for item in status.links
                },
            }

            meta["packet_tracer_links"] = links_record
            topo["metadata"] = meta

            # Update individual connection metadata
            mapping_lookup = {item.untm_connection_id: item for item in status.links}
            conns_list = topo.get("connections", [])
            for conn in conns_list:
                c_id = conn.get("id")
                if c_id in mapping_lookup:
                    item = mapping_lookup[c_id]
                    c_meta = dict(conn.get("metadata", {}))
                    c_meta["pt_source_dev"] = item.source_dev_name
                    c_meta["pt_source_port"] = item.source_port
                    c_meta["pt_dest_dev"] = item.dest_dev_name
                    c_meta["pt_dest_port"] = item.dest_port
                    c_meta["pt_cable_type"] = item.cable_type
                    c_meta["pt_connect_type_id"] = item.connect_type_id
                    c_meta["pt_build_status"] = item.status
                    c_meta["packet_tracer"] = {
                        "status": item.status,
                        "source_dev": item.source_dev_name,
                        "source_port": item.source_port,
                        "dest_dev": item.dest_dev_name,
                        "dest_port": item.dest_port,
                        "cable_type": item.cable_type,
                        "connect_type_id": item.connect_type_id,
                        "error_message": item.error_message,
                    }
                    conn["metadata"] = c_meta

            topo["connections"] = conns_list
            proj.topology_data = topo
            db.commit()
            logger.info(f"Persisted Packet Tracer link mappings for project {status.project_id}.")
        except Exception as e:
            logger.error(f"Failed to persist link mappings to project database: {e}")
            db.rollback()

    def _load_persisted_status(self, project_id: str, db: Session) -> Optional[PTMPLinkBuildStatusResponse]:
        """Reconstruct previous link build status from persisted project metadata if available."""
        try:
            proj = db.query(Project).filter(Project.id == project_id).first()
            if not proj or not proj.topology_data:
                return None

            topo = proj.topology_data
            meta = topo.get("metadata", {})
            build_info = meta.get("packet_tracer_links")
            if not build_info:
                return None

            mappings = build_info.get("mappings", {})
            link_items: List[PTMPLinkBuildItem] = []

            for conn in topo.get("connections", []):
                c_id = conn.get("id", "")
                m = mappings.get(c_id, {})
                link_items.append(
                    PTMPLinkBuildItem(
                        untm_connection_id=c_id,
                        source_untm_device_id=conn.get("source_device_id", ""),
                        source_dev_name=m.get("source_dev", "unknown"),
                        source_port=m.get("source_port", conn.get("source_interface", "eth0")),
                        dest_untm_device_id=conn.get("destination_device_id") or conn.get("target_device_id", ""),
                        dest_dev_name=m.get("dest_dev", "unknown"),
                        dest_port=m.get("dest_port", conn.get("destination_interface", "eth0")),
                        cable_type=m.get("cable_type", "straight"),
                        connect_type_id=m.get("connect_type_id", 8100),
                        status=m.get("status", "pending"),
                        error_message=m.get("error_message"),
                    )
                )

            return PTMPLinkBuildStatusResponse(
                project_id=project_id,
                build_id=build_info.get("build_id", "persisted"),
                status=build_info.get("status", "completed"),
                total_links=build_info.get("total_links", len(link_items)),
                created_count=build_info.get("created_count", 0),
                failed_count=build_info.get("failed_count", 0),
                skipped_count=0,
                links=link_items,
                message="Loaded persisted link build history from project metadata.",
            )
        except Exception as e:
            logger.debug(f"Could not load persisted link build status: {e}")
            return None


# Global singleton tracker instance
connection_tracker = PacketTracerConnectionTracker()
