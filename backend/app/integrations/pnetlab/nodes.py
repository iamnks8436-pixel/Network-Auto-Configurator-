"""PNETLab Node Creation, Template Inventory, Link Creation & Lifecycle Service (Task 13.4)."""
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from app.core.logging import logger
from app.importers.pnetlab_parser import map_template_to_role
from app.integrations.pnetlab.exceptions import PNETLabAPIError
from app.integrations.pnetlab.models import (
    PNETLabLabCreateRequest,
    PNETLabNodeCreateRequest,
    PNETLabNodeStatusSummary,
    PNETLabP2PLinkRequest,
    PNETLabTemplateInfo,
)
from app.schemas.untm import DeviceRole

# Preferred template order per UNTM DeviceRole
ROLE_TEMPLATE_PREFERENCES: Dict[DeviceRole, List[str]] = {
    DeviceRole.ROUTER: ["iol", "vios", "cisco_ios", "csr1000v", "c8000v", "dynamips", "vyos", "mikrotik"],
    DeviceRole.SWITCH_L2: ["iol-l2", "viosl2", "cisco_switch", "layer2-switch", "switch"],
    DeviceRole.SWITCH_L3: ["iol-l2", "viosl2", "nxos", "nexus", "layer3-switch"],
    DeviceRole.FIREWALL: ["asav", "pfsense", "fortinet", "paloalto"],
    DeviceRole.PC_HOST: ["vpcs", "vpc", "linux", "windows"],
    DeviceRole.SERVER: ["linux", "ubuntu", "alpine", "docker", "vpcs"],
    DeviceRole.CLOUD: ["cloud", "nat", "bridge"],
}


class PNETLabNodeService:
    """Manages PNETLab node templates, provisioning, P2P cabling, and lifecycle operations."""

    def __init__(self, client: Any):
        self._client = client

    def list_available_templates(self) -> List[PNETLabTemplateInfo]:
        """Discover installed/available node templates from PNETLab via GET /api/list/templates/."""
        resp = self._client.get("/api/list/templates/")
        data = resp.get("data") or {}
        templates: List[PNETLabTemplateInfo] = []

        if isinstance(data, dict):
            for tpl_key, tpl_val in data.items():
                # PNETLab /api/list/templates/ maps template_name -> description string or dict
                if isinstance(tpl_val, str):
                    # Entries ending with '.missing' or marked unavailable are not installed
                    is_missing = "missing" in tpl_key.lower() or "(missing)" in tpl_val.lower()
                    clean_name = tpl_key.replace(".missing", "")
                    role, _ = map_template_to_role(clean_name)
                    templates.append(
                        PNETLabTemplateInfo(
                            name=clean_name,
                            description=tpl_val,
                            available=not is_missing,
                            default_type="iol" if "iol" in clean_name.lower() else ("vpcs" if "vpc" in clean_name.lower() else "qemu"),
                            device_role=role.value,
                        )
                    )
                elif isinstance(tpl_val, dict):
                    clean_name = str(tpl_val.get("name") or tpl_key).replace(".missing", "")
                    is_missing = bool(tpl_val.get("missing", False)) or "missing" in str(tpl_key).lower()
                    role, _ = map_template_to_role(clean_name)
                    raw_imgs = tpl_val.get("images") or []
                    images = [str(i) for i in raw_imgs] if isinstance(raw_imgs, list) else []
                    templates.append(
                        PNETLabTemplateInfo(
                            name=clean_name,
                            description=tpl_val.get("description"),
                            available=not is_missing and (len(images) > 0 or tpl_val.get("available", True)),
                            images=images,
                            default_type=str(tpl_val.get("type") or ("vpcs" if "vpc" in clean_name.lower() else "qemu")),
                            default_cpu=int(tpl_val.get("cpu", 1)),
                            default_ram=int(tpl_val.get("ram", 512 if "vios" in clean_name.lower() else 1024)),
                            default_ethernet=int(tpl_val.get("ethernet", 4)),
                            device_role=role.value,
                        )
                    )
        return templates

    def match_device_to_template(
        self,
        role: DeviceRole,
        preferred_model: Optional[str] = None,
        available_templates: Optional[List[PNETLabTemplateInfo]] = None,
    ) -> Tuple[Optional[PNETLabTemplateInfo], Optional[str]]:
        """Match a UNTM DeviceRole/model to an installed PNETLab template.

        Returns (template_info, None) on match, or (None, clear_missing_reason) if unavailable.
        """
        templates = available_templates if available_templates is not None else self.list_available_templates()
        installed = [t for t in templates if t.available]
        by_name = {t.name.lower(): t for t in installed}

        # 1. Exact or substring match against preferred_model
        if preferred_model:
            pm = preferred_model.strip().lower()
            if pm in by_name:
                return by_name[pm], None
            for t in installed:
                if pm in t.name.lower() or t.name.lower() in pm:
                    return t, None

        # 2. Match against role preferences
        prefs = ROLE_TEMPLATE_PREFERENCES.get(role, [])
        for pref in prefs:
            if pref in by_name:
                return by_name[pref], None
            for t in installed:
                if pref in t.name.lower():
                    return t, None

        # 3. Match by mapped device_role
        for t in installed:
            if t.device_role == role.value:
                return t, None

        needed = preferred_model or ", ".join(prefs[:3]) or role.value
        return None, (
            f"No installed PNETLab template found for role '{role.value}' "
            f"(suggested: {needed}). Please install a compatible image in PNETLab."
        )

    def create_lab(self, req: PNETLabLabCreateRequest) -> Dict[str, Any]:
        """Create a new lab in PNETLab via POST /api/labs and open its session."""
        folder = req.path if req.path.startswith("/") else f"/{req.path}"
        payload = {
            "path": folder,
            "name": req.name,
            "version": req.version,
            "author": req.author,
            "description": req.description,
            "body": "",
        }
        logger.info("Creating PNETLab lab '%s' in '%s'...", req.name, folder)
        resp = self._client.post("/api/labs", json=payload)
        full_path = f"{folder.rstrip('/')}/{req.name}.unl"
        self._client.labs.open_lab_session(full_path)
        return resp

    def create_node(self, req: PNETLabNodeCreateRequest) -> str:
        """Provision a new node in the active lab session via POST /api/labs/session/nodes/add."""
        payload: Dict[str, Any] = {
            "name": req.name,
            "template": req.template,
            "type": req.type,
            "cpu": req.cpu,
            "ram": req.ram,
            "ethernet": req.ethernet,
            "serial": req.serial,
            "left": req.left,
            "top": req.top,
            "console": req.console,
            "nvram": 1024,
            "delay": 0,
            "config": 0,
            "count": 1,
            "postfix": 0,
        }
        if req.image:
            payload["image"] = req.image
        if req.icon:
            payload["icon"] = req.icon

        logger.info("Creating PNETLab node '%s' (template=%s)...", req.name, req.template)
        resp = self._client.post("/api/labs/session/nodes/add", json=payload)
        data = resp.get("data") or {}
        if isinstance(data, dict) and data.get("id") is not None:
            return str(data["id"])
        update_nodes = (resp.get("update") or {}).get("nodes") or {}
        if isinstance(update_nodes, dict):
            for nid, ndata in update_nodes.items():
                if isinstance(ndata, dict) and ndata.get("name") == req.name:
                    return str(nid)
            if len(update_nodes) == 1:
                return str(next(iter(update_nodes.keys())))
        # Fallback: look up node by name in current topology
        topo = self._client.labs.get_lab_topology()
        for nid, node in topo.nodes.items():
            if node.name == req.name:
                return nid
        raise PNETLabAPIError(f"Node '{req.name}' created but node ID was not returned.")

    def update_node(self, node_id: str, **fields: Any) -> Dict[str, Any]:
        """Update an existing node's configuration/coordinates."""
        payload = {"id": node_id, **fields}
        return self._client.post("/api/labs/session/nodes/edit", data=payload)

    def delete_node(self, node_id: str) -> Dict[str, Any]:
        """Delete a node from the active lab session."""
        return self._client.post("/api/labs/session/nodes/delete", json={"id": node_id})

    def start_node(self, node_id: str) -> Dict[str, Any]:
        """Start a node via POST /api/labs/session/nodes/start."""
        logger.info("Starting PNETLab node ID %s...", node_id)
        return self._client.post("/api/labs/session/nodes/start", json={"id": node_id})

    def stop_node(self, node_id: str) -> Dict[str, Any]:
        """Stop a node via POST /api/labs/session/nodes/stop."""
        logger.info("Stopping PNETLab node ID %s...", node_id)
        return self._client.post("/api/labs/session/nodes/stop", json={"id": node_id})

    def wipe_node(self, node_id: str) -> Dict[str, Any]:
        """Wipe NVRAM/disks for a node via POST /api/labs/session/nodes/wipe."""
        logger.info("Wiping PNETLab node ID %s...", node_id)
        return self._client.post("/api/labs/session/nodes/wipe", json={"id": node_id})

    def recover_node(self, node_id: str) -> Dict[str, Any]:
        """Recover a failed node by stopping, wiping, and restarting it."""
        logger.warning("Attempting recovery for PNETLab node ID %s (stop -> wipe -> start)...", node_id)
        try:
            self.stop_node(node_id)
        except Exception:
            pass
        self.wipe_node(node_id)
        return self.start_node(node_id)

    def get_node_statuses(self) -> Dict[str, int]:
        """Query runtime status (0=stopped, 2=running) of all lab nodes via POST /api/labs/session/nodestatus."""
        resp = self._client.post("/api/labs/session/nodestatus", data={})
        data = resp.get("data") or {}
        statuses: Dict[str, int] = {}
        if isinstance(data, dict):
            for nid, val in data.items():
                if isinstance(val, dict):
                    statuses[str(nid)] = int(val.get("status", 0))
                else:
                    try:
                        statuses[str(nid)] = int(val)
                    except (ValueError, TypeError):
                        statuses[str(nid)] = 0
        return statuses

    def get_node_console_port(self, node_id: str) -> Optional[int]:
        """Retrieve the dynamic Telnet console port for a node via POST /api/labs/session/nodes/port or topology."""
        data = None
        try:
            resp = self._client.post("/api/labs/session/nodes/port", json={"id": node_id})
            data = resp.get("data")
        except PNETLabAPIError:
            data = None
        if data is None:
            try:
                topo = self._client.labs.get_lab_topology()
                lnode = topo.nodes.get(str(node_id))
                if lnode and lnode.url:
                    data = lnode.url
            except Exception:
                pass
        if isinstance(data, int):
            return data
        if isinstance(data, str):
            # Might be '32769' or 'telnet://192.168.113.128:32769'
            m = re.search(r":(\d+)$", data.strip())
            if m:
                return int(m.group(1))
            if data.strip().isdigit():
                return int(data.strip())
        if isinstance(data, dict):
            port_val = data.get("port") or data.get("console_port")
            if port_val is not None:
                return int(port_val)
            url_val = data.get("url")
            if isinstance(url_val, str):
                m = re.search(r":(\d+)$", url_val.strip())
                if m:
                    return int(m.group(1))
        return None

    def get_node_summary(self, node_id: str, name: Optional[str] = None) -> PNETLabNodeStatusSummary:
        """Build a combined status and Telnet console endpoint summary for a node."""
        statuses = self.get_node_statuses()
        st = statuses.get(str(node_id), 0)
        port = self.get_node_console_port(str(node_id)) if st == 2 else None
        host = self._client.settings.HOST
        return PNETLabNodeStatusSummary(
            node_id=str(node_id),
            name=name,
            status=st,
            is_running=(st == 2),
            console_host=host,
            console_port=port,
            telnet_url=f"telnet://{host}:{port}" if port else None,
        )

    def create_p2p_link(self, req: PNETLabP2PLinkRequest) -> Dict[str, Any]:
        """Create a point-to-point Layer 2 link via POST /api/labs/session/networks/p2p."""
        payload = {
            "name": req.name,
            "src_id": req.src_id,
            "src_if": req.src_if,
            "dest_id": req.dest_id,
            "dest_if": req.dest_if,
        }
        logger.info(
            "Creating PNETLab P2P link: node %s (%s) <-> node %s (%s)",
            req.src_id, req.src_if, req.dest_id, req.dest_if,
        )
        return self._client.post("/api/labs/session/networks/p2p", json=payload)

    def wait_for_nodes_running(
        self,
        node_ids: List[str],
        timeout_sec: float = 60.0,
        poll_interval_sec: float = 2.0,
    ) -> Dict[str, int]:
        """Poll node statuses until all specified nodes are running (status == 2) or timeout."""
        targets = {str(nid) for nid in node_ids}
        start = time.time()
        last_statuses: Dict[str, int] = {}

        while True:
            last_statuses = self.get_node_statuses()
            if targets.issubset({nid for nid, st in last_statuses.items() if st == 2}):
                return last_statuses
            elapsed = time.time() - start
            if elapsed >= timeout_sec:
                return last_statuses
            time.sleep(min(poll_interval_sec, max(0.05, timeout_sec - elapsed)))

