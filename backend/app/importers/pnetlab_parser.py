"""PNETLab / EVE-NG .unl XML Topology Parser.

Safely parses PNETLab XML exports into the Universal Network Topology Model (UNTM v1.1.0).
Extracts nodes, interfaces, coordinates, and network connections while defending
against XML entity expansion (XXE/Billion Laughs) and malformed structures.
"""
import itertools
import re
from typing import Dict, List, Optional, Tuple, Any, Union
from pydantic import BaseModel, Field

try:
    import defusedxml.ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET

from app.schemas.untm import (
    UNTMTopology,
    DeviceModel,
    DeviceRole,
    DevicePosition,
    InterfaceModel,
    InterfaceType,
    ConnectionModel,
    LinkType,
)
from app.core.logging import logger


MAX_XML_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB limit


# Template to UNTM Device Role Mapping
TEMPLATE_ROLE_MAP: Dict[str, DeviceRole] = {
    # Routers
    "vios": DeviceRole.ROUTER,
    "cisco_router": DeviceRole.ROUTER,
    "cisco_ios": DeviceRole.ROUTER,
    "cisco_csr1000v": DeviceRole.ROUTER,
    "csr1000v": DeviceRole.ROUTER,
    "c8000v": DeviceRole.ROUTER,
    "vyos": DeviceRole.ROUTER,
    "mikrotik": DeviceRole.ROUTER,
    "juniper_vrr": DeviceRole.ROUTER,
    "huawei_vrp": DeviceRole.ROUTER,
    "dynamips": DeviceRole.ROUTER,
    "xr9k": DeviceRole.ROUTER,
    "xrv": DeviceRole.ROUTER,
    "xrv9k": DeviceRole.ROUTER,
    "router": DeviceRole.ROUTER,
    "ios": DeviceRole.ROUTER,

    # Switches L2
    "viosl2": DeviceRole.SWITCH_L2,
    "cisco_switch": DeviceRole.SWITCH_L2,
    "layer2-switch": DeviceRole.SWITCH_L2,
    "iol-l2": DeviceRole.SWITCH_L2,
    "switch": DeviceRole.SWITCH_L2,
    "switch_l2": DeviceRole.SWITCH_L2,

    # Switches L3
    "nexus": DeviceRole.SWITCH_L3,
    "nxos": DeviceRole.SWITCH_L3,
    "layer3-switch": DeviceRole.SWITCH_L3,
    "switch_l3": DeviceRole.SWITCH_L3,
    "arista": DeviceRole.SWITCH_L3,

    # Firewalls
    "asav": DeviceRole.FIREWALL,
    "fortinet": DeviceRole.FIREWALL,
    "paloalto": DeviceRole.FIREWALL,
    "pfsense": DeviceRole.FIREWALL,
    "checkpoint": DeviceRole.FIREWALL,
    "firepower": DeviceRole.FIREWALL,
    "pan": DeviceRole.FIREWALL,
    "firewall": DeviceRole.FIREWALL,

    # PC / Workstation / Host
    "vpc": DeviceRole.PC_HOST,
    "vpcs": DeviceRole.PC_HOST,
    "windows": DeviceRole.PC_HOST,
    "win": DeviceRole.PC_HOST,
    "client": DeviceRole.PC_HOST,
    "workstation": DeviceRole.PC_HOST,
    "host": DeviceRole.PC_HOST,
    "pc": DeviceRole.PC_HOST,
    "pc_host": DeviceRole.PC_HOST,

    # Servers
    "linux": DeviceRole.SERVER,
    "docker": DeviceRole.SERVER,
    "ubuntu": DeviceRole.SERVER,
    "debian": DeviceRole.SERVER,
    "centos": DeviceRole.SERVER,
    "alpine": DeviceRole.SERVER,
    "redhat": DeviceRole.SERVER,
    "server": DeviceRole.SERVER,

    # Cloud / Bridge
    "cloud": DeviceRole.CLOUD,
    "internet": DeviceRole.CLOUD,
    "nat": DeviceRole.CLOUD,
    "bridge": DeviceRole.CLOUD,
    "mgmt-cloud": DeviceRole.CLOUD,
}


def map_template_to_role(template: Optional[str]) -> Tuple[DeviceRole, float]:
    """Map a PNETLab node template name to a UNTM DeviceRole and confidence score.
    Returns (DeviceRole, confidence_score).
    """
    if not template:
        return DeviceRole.UNKNOWN, 0.5

    clean = template.strip().lower()

    # 1. Exact match
    if clean in TEMPLATE_ROLE_MAP:
        return TEMPLATE_ROLE_MAP[clean], 1.0

    # 2. Substring matching for compound names
    if "viosl2" in clean or "layer2" in clean:
        return DeviceRole.SWITCH_L2, 0.95
    if "vios" in clean or "csr" in clean or "c8000" in clean or "router" in clean:
        return DeviceRole.ROUTER, 0.95
    if "switch_l3" in clean or "layer3" in clean or "nxos" in clean:
        return DeviceRole.SWITCH_L3, 0.95
    if "switch" in clean:
        return DeviceRole.SWITCH_L2, 0.9
    if "asa" in clean or "forti" in clean or "palo" in clean or "firewall" in clean or "pfsense" in clean:
        return DeviceRole.FIREWALL, 0.95
    if "server" in clean or "docker" in clean or "ubuntu" in clean or "debian" in clean:
        return DeviceRole.SERVER, 0.9
    if "vpc" in clean or "host" in clean or "pc" in clean or "win" in clean:
        return DeviceRole.PC_HOST, 0.9
    if "cloud" in clean or "nat" in clean or "internet" in clean:
        return DeviceRole.CLOUD, 0.9

    return DeviceRole.UNKNOWN, 0.5


def infer_vendor(template: Optional[str], image: Optional[str]) -> Optional[str]:
    """Infer hardware/software vendor from template or image name."""
    combined = f"{template or ''} {image or ''}".lower()
    if any(k in combined for k in ["cisco", "vios", "csr", "ios", "nxos", "asav"]):
        return "Cisco"
    if "juniper" in combined or "vrr" in combined or "vsrx" in combined:
        return "Juniper"
    if "fortinet" in combined or "forti" in combined:
        return "Fortinet"
    if "mikrotik" in combined or "routeros" in combined:
        return "MikroTik"
    if "arista" in combined:
        return "Arista"
    if "paloalto" in combined or "pan" in combined:
        return "Palo Alto Networks"
    if any(k in combined for k in ["linux", "ubuntu", "debian", "alpine", "centos", "docker"]):
        return "Linux"
    if "windows" in combined or "win" in combined:
        return "Microsoft"
    return None


def infer_interface_type(name: str) -> InterfaceType:
    """Infer interface type from port name."""
    lower = name.lower()
    if lower.startswith(("gi", "fa", "et", "ge", "te", "xe", "en")):
        return InterfaceType.PHYSICAL
    if lower.startswith("lo"):
        return InterfaceType.LOOPBACK
    if lower.startswith("vl"):
        return InterfaceType.VLAN
    if lower.startswith("po"):
        return InterfaceType.PORT_CHANNEL
    if lower.startswith(("se", "serial")):
        return InterfaceType.PHYSICAL
    return InterfaceType.PHYSICAL


def infer_link_type(source_intf: str, dest_intf: str) -> LinkType:
    """Infer link medium from interface names."""
    combined = f"{source_intf} {dest_intf}".lower()
    if "se" in combined or "serial" in combined:
        return LinkType.SERIAL
    if "te" in combined or "10g" in combined:
        return LinkType.TEN_GIGABIT_ETHERNET
    if "gi" in combined or "ge" in combined or "1g" in combined:
        return LinkType.GIGABIT_ETHERNET
    if "fa" in combined or "fast" in combined:
        return LinkType.FAST_ETHERNET
    return LinkType.GIGABIT_ETHERNET


class PNETLabParseResult(BaseModel):
    """Result of parsing a PNETLab .unl XML file."""
    topology: UNTMTopology
    warnings: List[str] = Field(default_factory=list)
    unsupported_features: List[str] = Field(default_factory=list)
    node_count: int = 0
    network_count: int = 0
    connection_count: int = 0


class PNETLabParser:
    """Parser for PNETLab and EVE-NG .unl XML topology files."""

    @classmethod
    def check_xml_safety(cls, xml_text: str) -> None:
        """Inspect XML text for entity expansion or XXE vulnerabilities."""
        if len(xml_text.encode("utf-8")) > MAX_XML_SIZE_BYTES:
            raise ValueError(f"File size exceeds maximum allowed limit of {MAX_XML_SIZE_BYTES // (1024*1024)} MB.")

        # Disallow entity declarations and DTD external entity references
        upper = xml_text.upper()
        if "<!ENTITY" in upper:
            raise ValueError("XML entity declarations (XXE / Billion Laughs) are prohibited for security.")
        if "<!DOCTYPE" in upper and ("SYSTEM" in upper or "PUBLIC" in upper):
            raise ValueError("External DTD entity declarations are prohibited for security.")

    @classmethod
    def parse(
        cls,
        xml_content: Union[str, bytes],
        topology_name: Optional[str] = None
    ) -> PNETLabParseResult:
        """Parse raw XML content from a PNETLab .unl file into a UNTMTopology model."""
        # Convert bytes to string
        if isinstance(xml_content, bytes):
            try:
                xml_text = xml_content.decode("utf-8")
            except UnicodeDecodeError:
                xml_text = xml_content.decode("latin-1")
        else:
            xml_text = xml_content

        # 1. Security & safety checks
        cls.check_xml_safety(xml_text)

        # 2. XML parse using defusedxml or safe ElementTree
        try:
            root = ET.fromstring(xml_text)
        except Exception as e:
            raise ValueError(f"Invalid XML syntax in PNETLab file: {str(e)}") from e

        warnings: List[str] = []
        unsupported_features: List[str] = []

        # 3. Locate <topology> node (can be root or child of <lab>)
        topology_el = None
        lab_name = None

        if root.tag.lower() == "topology":
            topology_el = root
        elif root.tag.lower() == "lab":
            lab_name = root.get("name")
            topology_el = root.find("topology")
            if topology_el is None:
                # Case-insensitive search for <topology>
                for child in root:
                    if child.tag.lower() == "topology":
                        topology_el = child
                        break
        else:
            # Fallback: scan root children for topology
            for child in root:
                if child.tag.lower() == "topology":
                    topology_el = child
                    break

        if topology_el is None:
            warnings.append("No <topology> element found in XML. Created an empty topology.")
            empty_top = UNTMTopology(
                name=topology_name or lab_name or "PNETLab Imported Topology",
                source_platform="pnetlab",
                metadata={"imported_from": "unl"},
                devices=[],
                connections=[]
            )
            return PNETLabParseResult(
                topology=empty_top,
                warnings=warnings,
                unsupported_features=unsupported_features,
                node_count=0,
                network_count=0,
                connection_count=0
            )

        # Check for unsupported top-level topology elements (e.g. pictures, textobjects)
        for child in topology_el:
            tag_lower = child.tag.lower()
            if tag_lower not in ["nodes", "networks"]:
                unsupported_features.append(
                    f"Skipped unsupported XML section: <{child.tag}> (custom shapes or text annotations are not converted to UNTM nodes)."
                )

        # 4. Parse Networks (<networks><network id="..." name="..." type="..." left="..." top="..."/></networks>)
        networks_el = None
        for child in topology_el:
            if child.tag.lower() == "networks":
                networks_el = child
                break

        network_metadata: Dict[str, Dict[str, Any]] = {}
        if networks_el is not None:
            for net in networks_el:
                if net.tag.lower() != "network":
                    continue
                net_id = net.get("id")
                if not net_id:
                    continue
                network_metadata[str(net_id)] = {
                    "id": str(net_id),
                    "name": net.get("name") or f"Net-{net_id}",
                    "type": net.get("type", "bridge"),
                    "left": net.get("left"),
                    "top": net.get("top"),
                }

        # 5. Parse Nodes (<nodes><node ...><interface .../></node></nodes>)
        nodes_el = None
        for child in topology_el:
            if child.tag.lower() == "nodes":
                nodes_el = child
                break

        devices: List[DeviceModel] = []
        # Map: network_id -> List of (DeviceModel, InterfaceModel)
        network_endpoints: Dict[str, List[Tuple[DeviceModel, InterfaceModel]]] = {}
        seen_node_ids = set()

        if nodes_el is not None:
            for idx, node in enumerate(nodes_el):
                if node.tag.lower() != "node":
                    continue

                raw_id = node.get("id")
                if not raw_id:
                    raw_id = f"node_{idx + 1}"
                    warnings.append(f"Node at index {idx} was missing an 'id' attribute; generated '{raw_id}'.")

                node_id = str(raw_id)
                if node_id in seen_node_ids:
                    node_id = f"{node_id}_{idx}"
                    warnings.append(f"Duplicate node ID detected in XML: renamed to '{node_id}'.")
                seen_node_ids.add(node_id)

                node_name = node.get("name") or f"Node-{node_id}"
                template = node.get("template")
                node_type = node.get("type", "qemu")
                image = node.get("image")
                ram = node.get("ram")
                cpu = node.get("cpu")

                # Parse coordinates (support left/top or x/y)
                try:
                    pos_x = float(node.get("left") or node.get("x") or 0.0)
                except (ValueError, TypeError):
                    pos_x = 0.0
                try:
                    pos_y = float(node.get("top") or node.get("y") or 0.0)
                except (ValueError, TypeError):
                    pos_y = 0.0

                # Role mapping
                role, confidence = map_template_to_role(template)
                if role == DeviceRole.UNKNOWN:
                    if template:
                        warnings.append(f"Unrecognized node template '{template}' on device '{node_name}'. Assigned role 'unknown'.")
                    else:
                        warnings.append(f"Missing template on device '{node_name}'. Assigned role 'unknown'.")

                vendor = infer_vendor(template, image)

                # Collect node metadata
                meta: Dict[str, Any] = {
                    "pnetlab_type": node_type,
                    "template": template,
                    "image": image,
                    "count": node.get("count"),
                    "icon": node.get("icon"),
                }
                if ram:
                    meta["ram_mb"] = ram
                if cpu:
                    meta["cpu_cores"] = cpu

                # Parse interfaces
                interfaces: List[InterfaceModel] = []
                for intf_idx, intf in enumerate(node):
                    if intf.tag.lower() != "interface":
                        continue

                    intf_id_raw = intf.get("id") or f"intf_{intf_idx}"
                    intf_name = intf.get("name") or f"eth{intf_id_raw}"
                    intf_type = infer_interface_type(intf_name)
                    net_id = intf.get("network_id")

                    intf_meta: Dict[str, Any] = {
                        "pnetlab_id": intf_id_raw,
                    }
                    if net_id is not None and str(net_id) != "0":
                        intf_meta["network_id"] = str(net_id)

                    interface_obj = InterfaceModel(
                        id=str(intf_id_raw),
                        name=intf_name,
                        interface_type=intf_type,
                        admin_state="up",
                        operational_state="up",
                        metadata=intf_meta,
                    )
                    interfaces.append(interface_obj)

                device_obj = DeviceModel(
                    id=node_id,
                    hostname=node_name,
                    device_role=role,
                    vendor=vendor,
                    model=template or "Generic",
                    platform=node_type,
                    position=DevicePosition(x=pos_x, y=pos_y),
                    interfaces=interfaces,
                    metadata=meta,
                    detection_source="pnetlab",
                    confidence_score=confidence,
                )
                devices.append(device_obj)

                # Record connected interface endpoints for link reconstruction
                for interface_obj in interfaces:
                    net_id = interface_obj.metadata.get("network_id")
                    if net_id:
                        net_str = str(net_id)
                        if net_str not in network_endpoints:
                            network_endpoints[net_str] = []
                        network_endpoints[net_str].append((device_obj, interface_obj))

        # 6. Reconstruct Connections from Network Interconnects
        connections: List[ConnectionModel] = []
        all_referenced_networks = set(network_metadata.keys()).union(network_endpoints.keys())

        for net_id in sorted(all_referenced_networks):
            endpoints = network_endpoints.get(net_id, [])
            net_info = network_metadata.get(net_id, {"name": f"Net-{net_id}", "type": "bridge"})
            net_name = net_info.get("name", f"Net-{net_id}")

            if len(endpoints) == 2:
                # Point-to-Point Link
                dev1, intf1 = endpoints[0]
                dev2, intf2 = endpoints[1]
                conn_id = f"conn_net_{net_id}_{dev1.id}_{dev2.id}"
                link_type = infer_link_type(intf1.name, intf2.name)

                connections.append(
                    ConnectionModel(
                        id=conn_id,
                        source_device_id=dev1.id,
                        source_interface=intf1.name,
                        destination_device_id=dev2.id,
                        destination_interface=intf2.name,
                        link_type=link_type,
                        detection_source="pnetlab",
                        confidence_score=1.0,
                        metadata={
                            "network_id": net_id,
                            "network_name": net_name,
                            "link_topology": "point_to_point",
                        },
                    )
                )

            elif len(endpoints) > 2:
                # Multi-point / Shared Network Segment (e.g. switch or broadcast domain)
                warnings.append(
                    f"Shared network segment detected: network '{net_name}' (ID: {net_id}) connects {len(endpoints)} devices. Reconstructed pairwise mesh links."
                )
                for (dev_a, intf_a), (dev_b, intf_b) in itertools.combinations(endpoints, 2):
                    conn_id = f"conn_net_{net_id}_{dev_a.id}_{dev_b.id}"
                    link_type = infer_link_type(intf_a.name, intf_b.name)
                    connections.append(
                        ConnectionModel(
                            id=conn_id,
                            source_device_id=dev_a.id,
                            source_interface=intf_a.name,
                            destination_device_id=dev_b.id,
                            destination_interface=intf_b.name,
                            link_type=link_type,
                            detection_source="pnetlab",
                            confidence_score=0.9,
                            metadata={
                                "network_id": net_id,
                                "network_name": net_name,
                                "shared_segment": True,
                                "total_endpoints": len(endpoints),
                            },
                        )
                    )

            elif len(endpoints) == 1:
                # Dangling interface
                dev, intf = endpoints[0]
                warnings.append(
                    f"Dangling network segment: network '{net_name}' (ID: {net_id}) connects only device '{dev.hostname}' interface '{intf.name}'."
                )

            elif len(endpoints) == 0:
                warnings.append(
                    f"Unused network definition: network '{net_name}' (ID: {net_id}) has no connected device interfaces."
                )

        final_topology = UNTMTopology(
            name=topology_name or lab_name or "PNETLab Imported Topology",
            source_platform="pnetlab",
            schema_version="1.1.0",
            metadata={
                "pnetlab_lab_name": lab_name,
                "raw_network_count": len(network_metadata),
            },
            devices=devices,
            connections=connections,
        )

        logger.info(
            f"PNETLab XML parsed successfully: {len(devices)} devices, {len(connections)} connections, {len(warnings)} warnings."
        )

        return PNETLabParseResult(
            topology=final_topology,
            warnings=warnings,
            unsupported_features=unsupported_features,
            node_count=len(devices),
            network_count=len(network_metadata),
            connection_count=len(connections),
        )

