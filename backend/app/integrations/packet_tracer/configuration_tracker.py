"""Lifecycle state and persistence manager for Cisco Packet Tracer network configuration."""
import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.models.project import Project
from app.schemas.packet_tracer import (
    PTMPConfigStatusResponse,
    PTMPDeviceConfigPlan,
)


class PacketTracerConfigurationTracker:
    """Thread-safe lifecycle and persistence tracker for Packet Tracer network configurations."""

    def __init__(self):
        self._lock = threading.Lock()
        self._configs: Dict[str, PTMPConfigStatusResponse] = {}
        self._cancellation_tokens: Dict[str, bool] = {}

    def init_config(
        self,
        project_id: str,
        devices: List[PTMPDeviceConfigPlan],
    ) -> PTMPConfigStatusResponse:
        """Initialize a new configuration execution task for a project."""
        with self._lock:
            config_id = f"config_{uuid.uuid4().hex[:8]}"
            status = PTMPConfigStatusResponse(
                project_id=project_id,
                config_id=config_id,
                status="configuring",
                total_devices=len(devices),
                configured_count=0,
                failed_count=0,
                skipped_count=0,
                devices=devices,
                started_at=datetime.now(timezone.utc),
                message=f"Applying network configuration to {len(devices)} devices...",
            )
            self._configs[project_id] = status
            self._cancellation_tokens[project_id] = False
            return status

    def update_device_status(
        self,
        project_id: str,
        untm_device_id: str,
        status: str,
        error_message: Optional[str] = None,
        output_logs: Optional[List[str]] = None,
    ):
        """Update progress for an individual device during configuration."""
        with self._lock:
            if project_id not in self._configs:
                return

            c = self._configs[project_id]
            for d in c.devices:
                if d.untm_device_id == untm_device_id:
                    d.status = status
                    if error_message:
                        d.error_message = error_message
                    if output_logs:
                        d.output_logs.extend(output_logs)
                    break

            c.configured_count = sum(1 for d in c.devices if d.status == "success")
            c.failed_count = sum(1 for d in c.devices if d.status == "failed")
            c.skipped_count = sum(1 for d in c.devices if d.status == "skipped")

    def finish_config(
        self,
        project_id: str,
        db: Optional[Session] = None,
    ) -> PTMPConfigStatusResponse:
        """Finalize configuration lifecycle, compute end state, and persist to project database."""
        with self._lock:
            if project_id not in self._configs:
                return self.get_status(project_id, db=db)

            c = self._configs[project_id]
            c.completed_at = datetime.now(timezone.utc)

            is_cancelled = self._cancellation_tokens.get(project_id, False)

            if is_cancelled:
                c.status = "cancelled"
                c.message = f"Network configuration cancelled by operator. {c.configured_count}/{c.total_devices} devices configured."
            elif c.configured_count == c.total_devices:
                c.status = "completed"
                c.message = f"All {c.total_devices} devices successfully configured in Cisco Packet Tracer."
            elif c.configured_count > 0:
                c.status = "partial"
                c.message = f"Partially completed: {c.configured_count} succeeded, {c.failed_count} failed."
            else:
                c.status = "failed"
                c.message = "Network configuration failed: no devices could be configured."

            self._cancellation_tokens.pop(project_id, None)

        if db is not None:
            self._persist_config_to_project(c, db)

        return c

    def request_cancellation(self, project_id: str) -> bool:
        """Set cancellation flag for an active configuration task."""
        with self._lock:
            if project_id in self._configs and self._configs[project_id].status == "configuring":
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
    ) -> PTMPConfigStatusResponse:
        """Return real-time memory state or load persisted configuration status from database."""
        with self._lock:
            if project_id in self._configs:
                return self._configs[project_id]

        if db is not None:
            persisted = self._load_persisted_status(project_id, db)
            if persisted:
                with self._lock:
                    self._configs[project_id] = persisted
                return persisted

        return PTMPConfigStatusResponse(
            project_id=project_id,
            config_id="none",
            status="idle",
            total_devices=0,
            configured_count=0,
            failed_count=0,
            skipped_count=0,
            devices=[],
            message="No network configuration task has been executed for this project.",
        )

    def _persist_config_to_project(self, status: PTMPConfigStatusResponse, db: Session):
        """Save configuration results to project topology metadata without mutating original UNTM structure."""
        try:
            proj = db.query(Project).filter(Project.id == status.project_id).first()
            if not proj or not proj.topology_data:
                return

            topo = dict(proj.topology_data)
            meta = dict(topo.get("metadata", {}))

            meta["packet_tracer_config"] = {
                "config_id": status.config_id,
                "status": status.status,
                "total_devices": status.total_devices,
                "configured_count": status.configured_count,
                "failed_count": status.failed_count,
                "completed_at": status.completed_at.isoformat() if status.completed_at else None,
                "devices": [d.model_dump(mode="json") for d in status.devices],
            }

            topo["metadata"] = meta

            # Update individual device metadata with configuration status
            status_map = {d.untm_device_id: d for d in status.devices}
            devs_list = topo.get("devices", [])
            for dev in devs_list:
                did = str(dev.get("id"))
                if did in status_map:
                    plan = status_map[did]
                    dmeta = dict(dev.get("metadata", {}))
                    dmeta["pt_config_status"] = plan.status
                    dmeta["packet_tracer_config"] = {
                        "status": plan.status,
                        "commands_count": len(plan.commands),
                        "interfaces_configured": [
                            {"port": ifc.port_name, "ip": ifc.ip_address, "status": ifc.status}
                            for ifc in plan.interfaces
                        ],
                        "error_message": plan.error_message,
                    }
                    dev["metadata"] = dmeta

            topo["devices"] = devs_list
            proj.topology_data = topo
            db.commit()
            logger.info(f"Persisted Packet Tracer network configuration for project {status.project_id}.")
        except Exception as e:
            logger.error(f"Failed to persist network configuration to database: {e}")
            db.rollback()

    def _load_persisted_status(self, project_id: str, db: Session) -> Optional[PTMPConfigStatusResponse]:
        """Reconstruct previous configuration status from database if available."""
        try:
            proj = db.query(Project).filter(Project.id == project_id).first()
            if not proj or not proj.topology_data:
                return None

            topo = proj.topology_data
            meta = topo.get("metadata", {})
            cfg_info = meta.get("packet_tracer_config")
            if not cfg_info:
                return None

            devices_data = cfg_info.get("devices", [])
            devices: List[PTMPDeviceConfigPlan] = [
                PTMPDeviceConfigPlan(**d) for d in devices_data
            ]

            completed_at = None
            if cfg_info.get("completed_at"):
                try:
                    completed_at = datetime.fromisoformat(cfg_info["completed_at"])
                except Exception:
                    pass

            return PTMPConfigStatusResponse(
                project_id=project_id,
                config_id=cfg_info.get("config_id", "persisted"),
                status=cfg_info.get("status", "completed"),
                total_devices=cfg_info.get("total_devices", len(devices)),
                configured_count=cfg_info.get("configured_count", len(devices)),
                failed_count=cfg_info.get("failed_count", 0),
                skipped_count=cfg_info.get("skipped_count", 0),
                devices=devices,
                completed_at=completed_at,
                message=f"Loaded persisted configuration state ({cfg_info.get('status')}).",
            )
        except Exception as e:
            logger.error(f"Failed to load persisted configuration status: {e}")
            return None


# Global singleton tracker
configuration_tracker = PacketTracerConfigurationTracker()

