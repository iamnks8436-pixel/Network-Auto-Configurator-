"""Topology design, architecture, and role relationship analysis."""
from typing import List, Dict
import networkx as nx

from app.schemas.untm import UNTMTopology, DeviceModel, DeviceRole
from app.schemas.intelligence import (
    IntelligenceFinding,
    FindingSeverity,
    FindingCategory,
    FindingConfidence,
)


def analyze_design(
    topology: UNTMTopology,
    graph: nx.Graph,
    device_map: Dict[str, DeviceModel]
) -> List[IntelligenceFinding]:
    """Analyze high-level topology design patterns, role relationships, and perimeter considerations."""
    findings: List[IntelligenceFinding] = []

    # 1. Unknown Device Roles
    for dev_id, dev in device_map.items():
        if dev.device_role == DeviceRole.UNKNOWN:
            findings.append(
                IntelligenceFinding(
                    id=f"find_unknown_role_{dev_id}",
                    rule_id="RULE_UNKNOWN_DEVICE_ROLE",
                    title=f"Unclassified Device Role: {dev.hostname}",
                    description=(
                        f"Device '{dev.hostname}' has an unassigned or 'unknown' role. "
                        f"Assigning a specific role (Router, Switch, Firewall, Host, or Server) enables "
                        f"role-aware intelligence checks and configuration templates."
                    ),
                    severity=FindingSeverity.LOW,
                    category=FindingCategory.DESIGN,
                    affected_device_ids=[dev_id],
                    evidence=[
                        f"Device ID: '{dev_id}', Hostname: '{dev.hostname}'",
                        f"Current role: '{dev.device_role.value}'",
                        f"Platform/Vendor: {dev.platform or 'Unknown'}",
                    ],
                    recommended_remediation="Assign a recognized network role to this device in the inventory or canvas.",
                    confidence=FindingConfidence.HIGH,
                )
            )

    # 2. Unusual Router-to-Host direct connection in multi-tier topologies
    has_switches = any(
        d.device_role in [DeviceRole.SWITCH_L2, DeviceRole.SWITCH_L3, DeviceRole.SWITCH]
        for d in topology.devices
    )
    if has_switches and len(topology.devices) >= 4:
        for conn in topology.connections:
            dest = conn.destination_device_id or conn.target_device_id
            dev_src = device_map.get(conn.source_device_id)
            dev_dest = device_map.get(dest)

            if not dev_src or not dev_dest:
                continue

            is_router_host = (
                (dev_src.device_role == DeviceRole.ROUTER and dev_dest.device_role in [DeviceRole.PC_HOST, DeviceRole.HOST]) or
                (dev_dest.device_role == DeviceRole.ROUTER and dev_src.device_role in [DeviceRole.PC_HOST, DeviceRole.HOST])
            )

            if is_router_host:
                router = dev_src if dev_src.device_role == DeviceRole.ROUTER else dev_dest
                host = dev_dest if dev_src.device_role == DeviceRole.ROUTER else dev_src
                findings.append(
                    IntelligenceFinding(
                        id=f"find_direct_host_router_{conn.id}",
                        rule_id="RULE_DIRECT_HOST_ROUTER_LINK",
                        title=f"Direct Workstation Uplink to Router: {host.hostname} ↔ {router.hostname}",
                        description=(
                            f"Host '{host.hostname}' is connected directly to router '{router.hostname}'. "
                            f"In structured enterprise topologies, client workstations terminate on access-layer switches "
                            f"rather than directly consuming router ports."
                        ),
                        severity=FindingSeverity.LOW,
                        category=FindingCategory.DESIGN,
                        affected_device_ids=[router.id, host.id],
                        affected_connection_ids=[conn.id],
                        evidence=[
                            f"Router: '{router.hostname}', Host: '{host.hostname}'",
                            f"Connection ID: '{conn.id}'",
                        ],
                        recommended_remediation="Route client workstations through an access switch with VLAN segmentation.",
                        confidence=FindingConfidence.MEDIUM,
                    )
                )

    # 3. Perimeter Security / Firewall Absence in Multi-Router Topologies
    routers = [d for d in topology.devices if d.device_role == DeviceRole.ROUTER]
    firewalls = [d for d in topology.devices if d.device_role == DeviceRole.FIREWALL]
    clouds = [d for d in topology.devices if d.device_role == DeviceRole.CLOUD]

    if len(routers) >= 2 and len(firewalls) == 0 and len(topology.devices) >= 5:
        findings.append(
            IntelligenceFinding(
                id="find_missing_firewall_boundary",
                rule_id="RULE_PERIMETER_FIREWALL_ABSENCE",
                title="Absence of Dedicated Firewall / Security Gateway",
                description=(
                    f"Topology contains {len(routers)} routers and {len(topology.devices)} total devices, "
                    f"but lacks a dedicated firewall or security appliance. Perimeter filtering must rely "
                    f"on router ACLs."
                ),
                severity=FindingSeverity.INFORMATIONAL,
                category=FindingCategory.DESIGN,
                affected_device_ids=[r.id for r in routers],
                evidence=[
                    f"Router count: {len(routers)}, Firewall count: 0",
                    f"Cloud/external endpoints present: {len(clouds)}",
                ],
                recommended_remediation=(
                    "Evaluate inserting a stateful firewall appliance or enforcing strict border ACLs at boundary routers."
                ),
                confidence=FindingConfidence.LOW,
            )
        )

    return findings

