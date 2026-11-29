"""PNETLab Lab Discovery & Topology Retrieval Service (Task 13.3).

Handles:
- Discovering existing labs and folders via Laravel/UNetLab endpoints.
- Opening, joining, and destroying lab sessions.
- Retrieving lab metadata, runtime nodes, interfaces, and network links.
- Converting retrieved PNETLab topologies into NAC's Universal Network Topology Model (UNTM).
"""
from typing import Any, Dict, List, Optional, Tuple
from app.core.logging import logger
from app.importers.pnetlab_parser import (
    infer_interface_type,
    infer_link_type,
    infer_vendor,
    map_template_to_role,
)
from app.integrations.pnetlab.exceptions import PNETLabAPIError
from app.integrations.pnetlab.models import (
    PNETLabDiscoveryResult,
    PNETLabFolder,
    PNETLabLabMetadata,
    PNETLabLabSummary,
    PNETLabNetworkInfo,
    PNETLabNodeInfo,
    PNETLabTopologyData,
)
from app.schemas.untm import (
    ConnectionModel,
    DeviceModel,
    DevicePosition,
    DeviceRole,
    InterfaceModel,
    UNTMTopology,
)


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Safely convert coordinates or numeric strings (e.g. '45%' or '320') to float."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    try:
        cleaned = str(val).strip().rstrip("%")
        return float(cleaned)
    except (ValueError, TypeError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    """Safely convert values to int with fallback."""
    if val is None:
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


class PNETLabLabService:
    """Service for discovering labs and retrieving topologies from PNETLab 4.2.10+."""

    def __init__(self, client: Any):
        self._client = client

    def list_labs(self, folder: str = "/") -> PNETLabDiscoveryResult:
        """Discover existing labs and folders in PNETLab.

        Uses verified endpoint POST /store/public/admin/labs/getOwnLabs, with
        graceful normalization across PNETLab 4.2.x response shapes.
        """
        folders: List[PNETLabFolder] = []
        labs: List[PNETLabLabSummary] = []

        resp = self._client.post(
            "/store/public/admin/labs/getOwnLabs",
            json={"path": folder} if folder else {},
        )
        data = resp.get("data")

        # PNETLab getOwnLabs may return a dict with 'labs'/'folders' or a list of labs
        if isinstance(data, dict):
            raw_folders = data.get("folders", [])
            if isinstance(raw_folders, list):
                for f in raw_folders:
                    if isinstance(f, dict):
                        f_name = str(f.get("name") or f.get("path") or "").strip("/")
                        f_path = str(f.get("path") or f"/{f_name}")
                        if f_name:
                            folders.append(PNETLabFolder(name=f_name, path=f_path))
                    elif isinstance(f, str):
                        folders.append(PNETLabFolder(name=f.strip("/"), path=f if f.startswith("/") else f"/{f}"))

            raw_labs = data.get("labs", [])
            if isinstance(raw_labs, list):
                for item in raw_labs:
                    labs.append(self._parse_lab_summary(item, default_folder=folder))
            elif not raw_labs and not raw_folders:
                # Dict keyed by lab path or id
                for key, item in data.items():
                    if isinstance(item, dict):
                        labs.append(self._parse_lab_summary(item, fallback_path=str(key), default_folder=folder))
        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    if item.get("type") == "folder":
                        f_name = str(item.get("name") or item.get("path") or "")
                        f_path = str(item.get("path") or f"/{f_name}")
                        folders.append(PNETLabFolder(name=f_name, path=f_path))
                    else:
                        labs.append(self._parse_lab_summary(item, default_folder=folder))

        logger.info("Discovered %d labs and %d folders in PNETLab (folder='%s').", len(labs), len(folders), folder)
        return PNETLabDiscoveryResult(folders=folders, labs=labs, current_folder=folder)

    def _parse_lab_summary(
        self,
        item: Dict[str, Any],
        fallback_path: Optional[str] = None,
        default_folder: str = "/",
    ) -> PNETLabLabSummary:
        """Normalize a raw PNETLab lab entry into PNETLabLabSummary."""
        path = str(item.get("path") or item.get("lab_path") or fallback_path or "")
        name = str(item.get("name") or item.get("filename") or path.rsplit("/", 1)[-1] or "Unnamed Lab")
        if name.endswith(".unl") and item.get("name") is None:
            name = name[:-4]
        folder = default_folder
        if "/" in path:
            parent = path.rsplit("/", 1)[0]
            folder = parent if parent else "/"
        return PNETLabLabSummary(
            id=str(item["id"]) if item.get("id") is not None else None,
            name=name,
            path=path,
            description=item.get("description"),
            author=item.get("author"),
            version=str(item["version"]) if item.get("version") is not None else None,
            folder=folder,
            node_count=_safe_int(item.get("node_count", item.get("nodes_count", 0))),
            running_nodes=_safe_int(item.get("running_nodes", item.get("running", 0))),
            raw=item,
        )

    def open_lab_session(self, lab_path: str) -> Dict[str, Any]:
        """Instantiate/open a lab session via POST /api/labs/session/factory/create."""
        if not lab_path or not lab_path.strip():
            raise PNETLabAPIError("Lab path must not be empty.", status_code=400)
        normalized = lab_path if lab_path.startswith("/") else f"/{lab_path}"
        logger.info("Opening PNETLab lab session for '%s'...", normalized)
        return self._client.post("/api/labs/session/factory/create", json={"path": normalized})

    def join_lab_session(self, lab_session_id: str) -> Dict[str, Any]:
        """Join an already-active lab session via POST /api/labs/session/factory/join."""
        return self._client.post("/api/labs/session/factory/join", json={"lab_session": lab_session_id})

    def destroy_lab_session(self) -> Dict[str, Any]:
        """Destroy the current active lab session via POST /api/labs/session/factory/destroy."""
        return self._client.post("/api/labs/session/factory/destroy", json={})

    def get_lab_info(self) -> PNETLabLabMetadata:
        """Retrieve active lab metadata via GET /api/labs/session/info."""
        resp = self._client.get("/api/labs/session/info")
        data = resp.get("data") or {}
        if not isinstance(data, dict):
            data = {}
        return PNETLabLabMetadata(
            id=str(data["id"]) if data.get("id") is not None else None,
            name=str(data.get("name") or data.get("filename") or "Untitled Lab"),
            description=data.get("description"),
            body=data.get("body"),
            author=data.get("author"),
            version=str(data["version"]) if data.get("version") is not None else None,
            filename=data.get("filename"),
            path=data.get("path"),
            raw=data,
        )

    def get_lab_topology(self, lab_path: Optional[str] = None) -> PNETLabTopologyData:
        """Retrieve complete runtime topology (metadata, nodes, networks, links).

        If lab_path is specified, opens the lab session first.
        """
        if lab_path:
            self.open_lab_session(lab_path)

        metadata = self.get_lab_info()
        resp = self._client.get("/api/labs/session/topology")
        raw_data = resp.get("data") or {}
        if not isinstance(raw_data, dict):
            raw_data = {}

        nodes: Dict[str, PNETLabNodeInfo] = {}
        raw_nodes = raw_data.get("nodes") or {}
        if isinstance(raw_nodes, dict):
            for nid, ndata in raw_nodes.items():
                if not isinstance(ndata, dict):
                    continue
                node_id = str(ndata.get("id") or nid)
                intfs: Dict[str, Dict[str, Any]] = {}
                # PNETLab returns node interfaces under 'ethernets' or 'interfaces'
                raw_eth = ndata.get("ethernets") or ndata.get("interfaces") or {}
                if isinstance(raw_eth, dict):
                    for if_idx, if_info in raw_eth.items():
                        if isinstance(if_info, dict):
                            intfs[str(if_idx)] = if_info
                elif isinstance(raw_eth, list):
                    for idx, if_info in enumerate(raw_eth):
                        if isinstance(if_info, dict):
                            intfs[str(idx)] = if_info

                nodes[node_id] = PNETLabNodeInfo(
                    id=node_id,
                    name=str(ndata.get("name") or f"Node-{node_id}"),
                    template=str(ndata.get("template") or "unknown"),
                    type=str(ndata.get("type") or "qemu"),
                    image=ndata.get("image"),
                    cpu=_safe_int(ndata.get("cpu"), 1),
                    ram=_safe_int(ndata.get("ram"), 1024),
                    ethernet=_safe_int(ndata.get("ethernet"), max(4, len(intfs))),
                    serial=_safe_int(ndata.get("serial"), 0),
                    status=_safe_int(ndata.get("status"), 0),
                    console=ndata.get("console"),
                    url=ndata.get("url"),
                    left=_safe_float(ndata.get("left"), 0.0),
                    top=_safe_float(ndata.get("top"), 0.0),
                    icon=ndata.get("icon"),
                    interfaces=intfs,
                    raw=ndata,
                )

        networks: Dict[str, PNETLabNetworkInfo] = {}
        raw_nets = raw_data.get("networks") or {}
        if isinstance(raw_nets, dict):
            for net_id, net_data in raw_nets.items():
                if not isinstance(net_data, dict):
                    continue
                nid_str = str(net_data.get("id") or net_id)
                networks[nid_str] = PNETLabNetworkInfo(
                    id=nid_str,
                    name=str(net_data.get("name") or f"Net-{nid_str}"),
                    type=str(net_data.get("type") or "bridge"),
                    left=_safe_float(net_data.get("left"), 0.0),
                    top=_safe_float(net_data.get("top"), 0.0),
                    visibility=_safe_int(net_data.get("visibility"), 1),
                    icon=net_data.get("icon"),
                    raw=net_data,
                )

        raw_links = raw_data.get("links") or []
        links: List[Dict[str, Any]] = raw_links if isinstance(raw_links, list) else []

        return PNETLabTopologyData(
            metadata=metadata,
            nodes=nodes,
            networks=networks,
            links=links,
            raw_topology=raw_data,
        )

    def convert_to_untm(
        self,
        topology_data: PNETLabTopologyData,
        project_name: Optional[str] = None,
    ) -> UNTMTopology:
        """Convert retrieved PNETLab runtime topology into NAC's UNTMTopology v1.1.0."""
        devices: List[DeviceModel] = []
        node_id_to_hostname: Dict[str, str] = {}
        used_hostnames: set[str] = set()

        # Track network_id -> list of (device_id, interface_name)
        network_attachments: Dict[str, List[Tuple[str, str]]] = {}

        for node_id, node in topology_data.nodes.items():
            # Ensure unique hostname
            base_name = node.name.strip() or f"Node-{node_id}"
            hostname = base_name
            suffix = 1
            while hostname in used_hostnames:
                hostname = f"{base_name}_{suffix}"
                suffix += 1
            used_hostnames.add(hostname)
            node_id_to_hostname[node_id] = hostname

            role, confidence = map_template_to_role(node.template)
            vendor = infer_vendor(node.template, node.image)

            interfaces: List[InterfaceModel] = []
            for if_idx, if_info in node.interfaces.items():
                if_name = str(if_info.get("name") or f"eth{if_idx}")
                intf_model = InterfaceModel(
                    id=if_name,
                    name=if_name,
                    interface_type=infer_interface_type(if_name),
                    admin_status="up",
                )
                interfaces.append(intf_model)

                net_id = if_info.get("network_id")
                if net_id is not None and str(net_id) not in ("", "0", "None"):
                    network_attachments.setdefault(str(net_id), []).append((hostname, if_name))

            devices.append(
                DeviceModel(
                    id=hostname,
                    hostname=hostname,
                    device_role=role,
                    vendor=vendor,
                    model=node.template,
                    position=DevicePosition(x=node.left, y=node.top),
                    interfaces=interfaces,
                    detection_source="pnetlab",
                    confidence_score=confidence,
                    custom_properties={
                        "pnetlab_node_id": node.id,
                        "pnetlab_template": node.template,
                        "pnetlab_image": node.image,
                        "pnetlab_type": node.type,
                        "cpu": node.cpu,
                        "ram": node.ram,
                        "status": node.status,
                        "console": node.console,
                        "url": node.url,
                    },
                )
            )

        connections: List[ConnectionModel] = []
        seen_pairs: set[Tuple[str, str, str, str]] = set()
        link_counter = 1

        # 1. Process explicit links array if provided by PNETLab
        for link in topology_data.links:
            if not isinstance(link, dict):
                continue
            src_nid = str(link.get("src_id") or link.get("source_node_id") or "")
            dst_nid = str(link.get("dest_id") or link.get("destination_node_id") or "")
            src_if = str(link.get("src_if_name") or link.get("src_if") or "eth0")
            dst_if = str(link.get("dest_if_name") or link.get("dest_if") or "eth0")
            if src_nid in node_id_to_hostname and dst_nid in node_id_to_hostname:
                src_host = node_id_to_hostname[src_nid]
                dst_host = node_id_to_hostname[dst_nid]
                pair_key = tuple(sorted([(src_host, src_if), (dst_host, dst_if)]))
                flat_key = (pair_key[0][0], pair_key[0][1], pair_key[1][0], pair_key[1][1])
                if flat_key not in seen_pairs and src_host != dst_host:
                    seen_pairs.add(flat_key)
                    connections.append(
                        ConnectionModel(
                            id=f"link_{link_counter}",
                            source_device_id=src_host,
                            source_interface=src_if,
                            destination_device_id=dst_host,
                            destination_interface=dst_if,
                            link_type=infer_link_type(src_if, dst_if),
                        )
                    )
                    link_counter += 1

        # 2. Process network_id attachments (UNetLab/PNETLab P2P & bridge networks)
        for net_id, endpoints in network_attachments.items():
            if len(endpoints) == 2:
                (src_host, src_if), (dst_host, dst_if) = endpoints[0], endpoints[1]
                pair_key = tuple(sorted([(src_host, src_if), (dst_host, dst_if)]))
                flat_key = (pair_key[0][0], pair_key[0][1], pair_key[1][0], pair_key[1][1])
                if flat_key not in seen_pairs and src_host != dst_host:
                    seen_pairs.add(flat_key)
                    connections.append(
                        ConnectionModel(
                            id=f"link_{link_counter}",
                            source_device_id=src_host,
                            source_interface=src_if,
                            destination_device_id=dst_host,
                            destination_interface=dst_if,
                            link_type=infer_link_type(src_if, dst_if),
                        )
                    )
                    link_counter += 1
            elif len(endpoints) > 2:
                # Multi-access bridge: represent the PNETLab network as a CLOUD/bridge node
                net_info = topology_data.networks.get(net_id)
                bridge_id = net_info.name if net_info else f"Bridge_{net_id}"
                while bridge_id in used_hostnames:
                    bridge_id = f"{bridge_id}_{net_id}"
                used_hostnames.add(bridge_id)

                bridge_intfs: List[InterfaceModel] = []
                for idx, (dev_host, dev_if) in enumerate(endpoints):
                    b_if = f"port{idx}"
                    bridge_intfs.append(InterfaceModel(id=b_if, name=b_if))
                    connections.append(
                        ConnectionModel(
                            id=f"link_{link_counter}",
                            source_device_id=dev_host,
                            source_interface=dev_if,
                            destination_device_id=bridge_id,
                            destination_interface=b_if,
                            link_type=infer_link_type(dev_if, b_if),
                        )
                    )
                    link_counter += 1

                devices.append(
                    DeviceModel(
                        id=bridge_id,
                        hostname=bridge_id,
                        device_role=DeviceRole.CLOUD,
                        position=DevicePosition(
                            x=net_info.left if net_info else 0.0,
                            y=net_info.top if net_info else 0.0,
                        ),
                        interfaces=bridge_intfs,
                        detection_source="pnetlab",
                        custom_properties={"pnetlab_network_id": net_id, "pnetlab_network_type": net_info.type if net_info else "bridge"},
                    )
                )

        return UNTMTopology(
            name=project_name or topology_data.metadata.name or "PNETLab Imported Topology",
            description=topology_data.metadata.description,
            devices=devices,
            connections=connections,
            metadata={
                "source": "pnetlab_live",
                "pnetlab_lab_path": topology_data.metadata.path,
                "pnetlab_author": topology_data.metadata.author,
                "pnetlab_version": topology_data.metadata.version,
            },
        )
