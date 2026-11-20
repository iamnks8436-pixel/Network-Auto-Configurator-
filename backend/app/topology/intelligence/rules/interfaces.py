"""Interface utilization, endpoint consistency, and dangling port analysis."""
from collections import defaultdict
from typing import List, Dict, Set
import networkx as nx

from app.schemas.untm import UNTMTopology, DeviceModel, DeviceRole
from app.schemas.intelligence import (
    IntelligenceFinding,
    FindingSeverity,
    FindingCategory,
    FindingConfidence,
)


def analyze_interfaces(
    topology: UNTMTopology,
    graph: nx.Graph,
    device_map: Dict[str, DeviceModel]
) -> List[IntelligenceFinding]:
    """Analyze interface assignments, dangling ports, endpoint consistency, and duplicate IDs."""
    findings: List[IntelligenceFinding] = []

    # Map of (device_id, interface_id_or_name) that are actively connected
    connected_ports: Set[Tuple[str, str]] = set()

    # 1. Endpoint Consistency and Invalid References
    for conn in topology.connections:
        dest_id = conn.destination_device_id or conn.target_device_id

        # Check source device existence
        if conn.source_device_id not in device_map:
            findings.append(
                IntelligenceFinding(
                    id=f"find_invalid_src_{conn.id}",
                    rule_id="RULE_INVALID_DEVICE_ENDPOINT",
                    title=f"Nonexistent Source Device Reference in Link {conn.id}",
                    description=(
                        f"Connection '{conn.id}' references source device ID '{conn.source_device_id}', "
                        f"which does not exist in the topology device inventory."
                    ),
                    severity=FindingSeverity.CRITICAL,
                    category=FindingCategory.INTERFACES,
                    affected_connection_ids=[conn.id],
                    evidence=[
                        f"Connection ID: '{conn.id}'",
                        f"Targeted source device ID: '{conn.source_device_id}' (missing)",
                    ],
                    recommended_remediation="Correct the source device ID or remove the broken connection.",
                    confidence=FindingConfidence.HIGH,
                )
            )

        # Check destination device existence
        if dest_id and dest_id not in device_map:
            findings.append(
                IntelligenceFinding(
                    id=f"find_invalid_dest_{conn.id}",
                    rule_id="RULE_INVALID_DEVICE_ENDPOINT",
                    title=f"Nonexistent Destination Device Reference in Link {conn.id}",
                    description=(
                        f"Connection '{conn.id}' references destination device ID '{dest_id}', "
                        f"which does not exist in the topology device inventory."
                    ),
                    severity=FindingSeverity.CRITICAL,
                    category=FindingCategory.INTERFACES,
                    affected_connection_ids=[conn.id],
                    evidence=[
                        f"Connection ID: '{conn.id}'",
                        f"Targeted destination device ID: '{dest_id}' (missing)",
                    ],
                    recommended_remediation="Correct the destination device ID or remove the broken connection.",
                    confidence=FindingConfidence.HIGH,
                )
            )

        # Check interface existence on existing devices
        src_dev = device_map.get(conn.source_device_id)
        if src_dev and conn.source_interface:
            src_ports = {i.name for i in src_dev.interfaces}.union({i.id for i in src_dev.interfaces})
            if src_ports and conn.source_interface not in src_ports:
                findings.append(
                    IntelligenceFinding(
                        id=f"find_missing_src_intf_{conn.id}",
                        rule_id="RULE_MISSING_INTERFACE_ENDPOINT",
                        title=f"Undeclared Port on {src_dev.hostname}: {conn.source_interface}",
                        description=(
                            f"Connection '{conn.id}' terminates on interface '{conn.source_interface}', "
                            f"which is not declared in '{src_dev.hostname}'s interface list."
                        ),
                        severity=FindingSeverity.HIGH,
                        category=FindingCategory.INTERFACES,
                        affected_device_ids=[src_dev.id],
                        affected_connection_ids=[conn.id],
                        evidence=[
                            f"Device: '{src_dev.hostname}', Referenced port: '{conn.source_interface}'",
                            f"Declared interfaces: {', '.join(src_ports)}",
                        ],
                        recommended_remediation=f"Declare interface '{conn.source_interface}' on '{src_dev.hostname}' or adjust link termination.",
                        confidence=FindingConfidence.HIGH,
                    )
                )
            connected_ports.add((conn.source_device_id, conn.source_interface))

        dest_dev = device_map.get(dest_id)
        dest_intf = conn.destination_interface or conn.target_interface
        if dest_dev and dest_intf:
            dest_ports = {i.name for i in dest_dev.interfaces}.union({i.id for i in dest_dev.interfaces})
            if dest_ports and dest_intf not in dest_ports:
                findings.append(
                    IntelligenceFinding(
                        id=f"find_missing_dest_intf_{conn.id}",
                        rule_id="RULE_MISSING_INTERFACE_ENDPOINT",
                        title=f"Undeclared Port on {dest_dev.hostname}: {dest_intf}",
                        description=(
                            f"Connection '{conn.id}' terminates on interface '{dest_intf}', "
                            f"which is not declared in '{dest_dev.hostname}'s interface list."
                        ),
                        severity=FindingSeverity.HIGH,
                        category=FindingCategory.INTERFACES,
                        affected_device_ids=[dest_dev.id],
                        affected_connection_ids=[conn.id],
                        evidence=[
                            f"Device: '{dest_dev.hostname}', Referenced port: '{dest_intf}'",
                            f"Declared interfaces: {', '.join(dest_ports)}",
                        ],
                        recommended_remediation=f"Declare interface '{dest_intf}' on '{dest_dev.hostname}' or adjust link termination.",
                        confidence=FindingConfidence.HIGH,
                    )
                )
            connected_ports.add((dest_id, dest_intf))

        # Check unresolved link endpoints
        if conn.is_unresolved or not conn.source_interface or not dest_intf:
            findings.append(
                IntelligenceFinding(
                    id=f"find_unresolved_{conn.id}",
                    rule_id="RULE_DANGLING_UNRESOLVED_LINK",
                    title=f"Unresolved Link Endpoints on Connection {conn.id}",
                    description=(
                        f"Connection '{conn.id}' has missing or unresolved interface endpoints "
                        f"({conn.source_interface or 'unknown'} ↔ {dest_intf or 'unknown'})."
                    ),
                    severity=FindingSeverity.MEDIUM,
                    category=FindingCategory.INTERFACES,
                    affected_connection_ids=[conn.id],
                    evidence=[
                        f"Source interface: '{conn.source_interface}'",
                        f"Destination interface: '{dest_intf}'",
                        f"is_unresolved flag: {conn.is_unresolved}",
                    ],
                    recommended_remediation="Explicitly specify physical or logical interface port names for both endpoints.",
                    confidence=FindingConfidence.HIGH,
                )
            )

    # 2. Duplicate Interface Identifiers on the same device
    for dev_id, dev in device_map.items():
        seen_ids = set()
        for intf in dev.interfaces:
            if intf.id in seen_ids:
                findings.append(
                    IntelligenceFinding(
                        id=f"find_dup_intf_{dev_id}_{intf.id}",
                        rule_id="RULE_DUPLICATE_INTERFACE_ID",
                        title=f"Duplicate Interface ID '{intf.id}' on Device {dev.hostname}",
                        description=(
                            f"Device '{dev.hostname}' declares multiple interfaces sharing the exact same identifier '{intf.id}'. "
                            f"This causes interface ambiguity during configuration parsing and addressing."
                        ),
                        severity=FindingSeverity.HIGH,
                        category=FindingCategory.INTERFACES,
                        affected_device_ids=[dev_id],
                        evidence=[f"Device: '{dev.hostname}', Duplicate interface ID: '{intf.id}'"],
                        recommended_remediation=f"Ensure all interfaces on '{dev.hostname}' have unique IDs.",
                        confidence=FindingConfidence.HIGH,
                    )
                )
            seen_ids.add(intf.id)

    # 3. Unconnected Interfaces
    for dev_id, dev in device_map.items():
        unconnected_intfs = []
        for intf in dev.interfaces:
            # Check if this port or its name is connected
            is_active = (dev_id, intf.name) in connected_ports or (dev_id, intf.id) in connected_ports
            if not is_active:
                unconnected_intfs.append(intf.name)

        if unconnected_intfs:
            # Distinguish: for switches, having spare ports is normal (Informational)
            # For routers, having unassigned declared interfaces is Low
            is_switch = dev.device_role in [DeviceRole.SWITCH_L2, DeviceRole.SWITCH]
            sev = FindingSeverity.INFORMATIONAL if is_switch else FindingSeverity.LOW

            findings.append(
                IntelligenceFinding(
                    id=f"find_unconnected_ports_{dev_id}",
                    rule_id="RULE_UNCONNECTED_INTERFACES",
                    title=f"Unconnected Interfaces on {dev.hostname} ({len(unconnected_intfs)} ports)",
                    description=(
                        f"Device '{dev.hostname}' ({dev.device_role.value}) has {len(unconnected_intfs)} declared "
                        f"interface(s) with no active link: {', '.join(unconnected_intfs[:5])}"
                        f"{'...' if len(unconnected_intfs) > 5 else ''}. "
                        f"{'This is normal for unused switch capacity.' if is_switch else 'Verify if links are planned.'}"
                    ),
                    severity=sev,
                    category=FindingCategory.INTERFACES,
                    affected_device_ids=[dev_id],
                    evidence=[
                        f"Device: '{dev.hostname}', Role: '{dev.device_role.value}'",
                        f"Total interfaces: {len(dev.interfaces)}, Unconnected: {len(unconnected_intfs)}",
                        f"Unconnected ports: {', '.join(unconnected_intfs[:8])}",
                    ],
                    recommended_remediation=(
                        f"Assign links to ports or administratively shut down unused interfaces ('shutdown') for security."
                    ),
                    confidence=FindingConfidence.HIGH,
                )
            )

    return findings

