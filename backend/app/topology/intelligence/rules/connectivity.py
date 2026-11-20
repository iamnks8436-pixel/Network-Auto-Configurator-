"""Device connectivity analysis rules."""
from typing import List, Dict
import networkx as nx

from app.schemas.untm import UNTMTopology, DeviceModel, DeviceRole
from app.schemas.intelligence import (
    IntelligenceFinding,
    FindingSeverity,
    FindingCategory,
    FindingConfidence,
)


def analyze_connectivity(
    topology: UNTMTopology,
    graph: nx.Graph,
    device_map: Dict[str, DeviceModel]
) -> List[IntelligenceFinding]:
    """Analyze device connectivity, degree distribution, and graph partitions."""
    findings: List[IntelligenceFinding] = []

    # 1. Completely isolated devices (degree == 0)
    for dev_id, dev in device_map.items():
        deg = graph.degree(dev_id) if graph.has_node(dev_id) else 0
        if deg == 0:
            sev = (
                FindingSeverity.CRITICAL
                if dev.device_role in [DeviceRole.ROUTER, DeviceRole.SWITCH_L2, DeviceRole.SWITCH_L3, DeviceRole.FIREWALL]
                else FindingSeverity.HIGH
            )
            findings.append(
                IntelligenceFinding(
                    id=f"find_isolated_{dev_id}",
                    rule_id="RULE_ISOLATED_DEVICE",
                    title=f"Completely Isolated Device: {dev.hostname}",
                    description=(
                        f"Device '{dev.hostname}' ({dev.device_role.value}) has 0 physical or logical connections "
                        f"attached. It cannot communicate with any other device in the network."
                    ),
                    severity=sev,
                    category=FindingCategory.CONNECTIVITY,
                    affected_device_ids=[dev_id],
                    evidence=[
                        f"Device ID: '{dev_id}', Hostname: '{dev.hostname}'",
                        f"Graph degree: 0 active links",
                        f"Configured interfaces: {len(dev.interfaces)}",
                    ],
                    recommended_remediation=(
                        f"Connect '{dev.hostname}' to a distribution or access switch/router, "
                        f"or remove it from the topology if it is unneeded."
                    ),
                    confidence=FindingConfidence.HIGH,
                )
            )

    # 2. Stub router or core switch (degree == 1 for infrastructure nodes)
    # Note: PC/Host or Server having degree 1 is normal access cabling and NOT flagged as an error.
    for dev_id, dev in device_map.items():
        deg = graph.degree(dev_id) if graph.has_node(dev_id) else 0
        if deg == 1:
            if dev.device_role in [DeviceRole.ROUTER, DeviceRole.SWITCH_L3]:
                findings.append(
                    IntelligenceFinding(
                        id=f"find_stub_router_{dev_id}",
                        rule_id="RULE_STUB_INFRASTRUCTURE_DEVICE",
                        title=f"Single-Uplink Infrastructure Node: {dev.hostname}",
                        description=(
                            f"{dev.device_role.value.capitalize()} '{dev.hostname}' has only 1 active link. "
                            f"While common for leaf spoke sites, core or distribution routers with single uplinks "
                            f"offer zero transit or gateway redundancy."
                        ),
                        severity=FindingSeverity.MEDIUM,
                        category=FindingCategory.CONNECTIVITY,
                        affected_device_ids=[dev_id],
                        evidence=[
                            f"Device ID: '{dev_id}', Hostname: '{dev.hostname}', Role: '{dev.device_role.value}'",
                            f"Graph degree: 1 link",
                        ],
                        recommended_remediation=(
                            f"Add a secondary uplink to a redundant switch or router to establish dual-homing."
                        ),
                        confidence=FindingConfidence.HIGH,
                    )
                )

    # 3. Disconnected topology components (graph partitioning)
    if len(graph) > 1:
        components = list(nx.connected_components(graph))
        # Filter out purely isolated nodes so we don't double-penalize single unconnected items
        multi_node_components = [c for c in components if len(c) > 1]

        if len(components) > 1:
            comp_summaries = []
            all_partitioned_devs = []
            for idx, comp in enumerate(components):
                comp_hostnames = [device_map[node_id].hostname for node_id in comp if node_id in device_map]
                comp_summaries.append(f"Partition {idx + 1} ({len(comp)} devices): {', '.join(comp_hostnames[:4])}{'...' if len(comp_hostnames) > 4 else ''}")
                all_partitioned_devs.extend(list(comp))

            findings.append(
                IntelligenceFinding(
                    id="find_partitioned_topology",
                    rule_id="RULE_PARTITIONED_TOPOLOGY",
                    title=f"Fragmented Network: {len(components)} Disconnected Partitions",
                    description=(
                        f"The network topology is fragmented into {len(components)} completely isolated partitions. "
                        f"Devices in one partition cannot route or bridge packets to devices in another partition."
                    ),
                    severity=FindingSeverity.CRITICAL,
                    category=FindingCategory.CONNECTIVITY,
                    affected_device_ids=all_partitioned_devs,
                    evidence=comp_summaries,
                    recommended_remediation=(
                        f"Provision interconnecting links (inter-switch trunks or router-to-router point-to-point links) "
                        f"between the isolated partitions to unify network reachability."
                    ),
                    confidence=FindingConfidence.HIGH,
                )
            )

    # 4. Unusually high fanout (potential congestion bottleneck)
    total_nodes = len(graph)
    if total_nodes >= 6:
        for dev_id, dev in device_map.items():
            deg = graph.degree(dev_id) if graph.has_node(dev_id) else 0
            if deg > 16 or (deg > 0.7 * total_nodes and deg >= 5):
                findings.append(
                    IntelligenceFinding(
                        id=f"find_high_fanout_{dev_id}",
                        rule_id="RULE_UNUSUALLY_HIGH_FANOUT",
                        title=f"High-Density Fanout Node: {dev.hostname}",
                        description=(
                            f"Device '{dev.hostname}' ({dev.device_role.value}) directly terminates {deg} links "
                            f"({int(deg / total_nodes * 100)}% of the total network). This indicates a single-point aggregation "
                            f"bottleneck and over-subscription risk."
                        ),
                        severity=FindingSeverity.LOW,
                        category=FindingCategory.CONNECTIVITY,
                        affected_device_ids=[dev_id],
                        evidence=[
                            f"Terminated links: {deg} of {topology.connections}",
                            f"Device degree: {deg}",
                        ],
                        recommended_remediation=(
                            f"Distribute downstream access links across multiple access/distribution switches."
                        ),
                        confidence=FindingConfidence.MEDIUM,
                    )
                )

    return findings

