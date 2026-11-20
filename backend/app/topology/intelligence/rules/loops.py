"""Graph cycles, Layer 2 loop heuristics, duplicate links, and self-connections."""
from collections import defaultdict
from typing import List, Dict, Tuple
import networkx as nx

from app.schemas.untm import UNTMTopology, DeviceModel, DeviceRole
from app.schemas.intelligence import (
    IntelligenceFinding,
    FindingSeverity,
    FindingCategory,
    FindingConfidence,
)


def analyze_loops_and_connections(
    topology: UNTMTopology,
    graph: nx.Graph,
    device_map: Dict[str, DeviceModel]
) -> List[IntelligenceFinding]:
    """Analyze cycles, distinguishing L2 broadcast loops from L3 routed redundancy,
    and detect duplicate parallel links or self-loops.
    """
    findings: List[IntelligenceFinding] = []

    # 1. Self-Connections
    for conn in topology.connections:
        dest = conn.destination_device_id or conn.target_device_id
        if conn.source_device_id and dest and conn.source_device_id == dest:
            dev = device_map.get(conn.source_device_id)
            name = dev.hostname if dev else conn.source_device_id
            findings.append(
                IntelligenceFinding(
                    id=f"find_self_loop_{conn.id}",
                    rule_id="RULE_SELF_CONNECTION",
                    title=f"Self-Looping Link on Device: {name}",
                    description=(
                        f"Connection '{conn.id}' connects device '{name}' back to itself "
                        f"({conn.source_interface} ↔ {conn.destination_interface or conn.target_interface}). "
                        f"Physical self-loops cause immediate broadcast and MAC flapping hazards."
                    ),
                    severity=FindingSeverity.HIGH,
                    category=FindingCategory.LOOPS_AND_LINKS,
                    affected_device_ids=[conn.source_device_id],
                    affected_connection_ids=[conn.id],
                    evidence=[
                        f"Connection ID: '{conn.id}'",
                        f"Source device: '{conn.source_device_id}', Destination device: '{dest}'",
                        f"Interfaces: '{conn.source_interface}' ↔ '{conn.destination_interface or conn.target_interface}'",
                    ],
                    recommended_remediation=(
                        f"Remove the self-connecting physical link. If an internal testing loop is required, "
                        f"configure a logical Loopback interface instead."
                    ),
                    confidence=FindingConfidence.HIGH,
                )
            )

    # 2. Duplicate Parallel Links (multiple physical links between same pair of devices)
    pair_conns: Dict[Tuple[str, str], List[str]] = defaultdict(list)
    pair_meta: Dict[Tuple[str, str], List[Dict]] = defaultdict(list)

    for conn in topology.connections:
        dest = conn.destination_device_id or conn.target_device_id
        if not conn.source_device_id or not dest or conn.source_device_id == dest:
            continue

        pair_key = tuple(sorted([conn.source_device_id, dest]))
        pair_conns[pair_key].append(conn.id)
        pair_meta[pair_key].append(getattr(conn, "metadata", {}) or {})

    for (dev_a, dev_b), conn_ids in pair_conns.items():
        if len(conn_ids) > 1:
            # Check if links are documented as LACP / EtherChannel / Port-Channel
            all_metas = pair_meta[(dev_a, dev_b)]
            is_aggregated = any(
                m.get("port_channel") or m.get("lacp") or m.get("etherchannel") or m.get("shared_segment")
                for m in all_metas
            )

            dev_a_obj = device_map.get(dev_a)
            dev_b_obj = device_map.get(dev_b)
            name_a = dev_a_obj.hostname if dev_a_obj else dev_a
            name_b = dev_b_obj.hostname if dev_b_obj else dev_b

            if not is_aggregated:
                findings.append(
                    IntelligenceFinding(
                        id=f"find_duplicate_links_{dev_a}_{dev_b}",
                        rule_id="RULE_UNBUNDLED_PARALLEL_LINKS",
                        title=f"Unbundled Parallel Links: {name_a} ↔ {name_b}",
                        description=(
                            f"Detected {len(conn_ids)} separate parallel connections between '{name_a}' and '{name_b}' "
                            f"without an active link aggregation group (LAG / LACP / Port-Channel). "
                            f"In a switched network, Spanning Tree will block one of these links unless bundled."
                        ),
                        severity=FindingSeverity.MEDIUM,
                        category=FindingCategory.LOOPS_AND_LINKS,
                        affected_device_ids=[dev_a, dev_b],
                        affected_connection_ids=conn_ids,
                        evidence=[
                            f"Devices: '{name_a}' and '{name_b}'",
                            f"Parallel link count: {len(conn_ids)} links",
                            f"Connection IDs: {', '.join(conn_ids)}",
                        ],
                        recommended_remediation=(
                            f"Bundle the parallel interfaces into an LACP Port-Channel (EtherChannel) to utilize "
                            f"aggregate bandwidth and prevent STP port blocking."
                        ),
                        confidence=FindingConfidence.HIGH,
                    )
                )

    # 3. Graph Cycles Analysis (Differentiating L2 Broadcast Loops vs L3 Routed Meshes)
    if len(graph) >= 3:
        try:
            cycles = nx.cycle_basis(graph)
        except Exception:
            cycles = []

        seen_cycle_sets = set()

        for cycle_nodes in cycles:
            cycle_key = tuple(sorted(cycle_nodes))
            if cycle_key in seen_cycle_sets or len(cycle_nodes) < 3:
                continue
            seen_cycle_sets.add(cycle_key)

            cycle_roles = [
                device_map[n].device_role for n in cycle_nodes if n in device_map
            ]
            cycle_hostnames = [
                device_map[n].hostname for n in cycle_nodes if n in device_map
            ]

            # Find matching connection IDs in this cycle
            cycle_conn_ids = []
            for i in range(len(cycle_nodes)):
                u = cycle_nodes[i]
                v = cycle_nodes[(i + 1) % len(cycle_nodes)]
                for conn in topology.connections:
                    dest = conn.destination_device_id or conn.target_device_id
                    if (conn.source_device_id == u and dest == v) or (conn.source_device_id == v and dest == u):
                        cycle_conn_ids.append(conn.id)

            # Heuristic: Is this cycle entirely switches (Layer 2 loop risk)?
            all_switches = all(
                r in [DeviceRole.SWITCH_L2, DeviceRole.SWITCH]
                for r in cycle_roles
            )
            has_routers = any(
                r in [DeviceRole.ROUTER, DeviceRole.FIREWALL]
                for r in cycle_roles
            )

            # Check if this cycle is an artifact of a shared network segment (e.g. multi-endpoint broadcast domain)
            cycle_conns = [c for c in topology.connections if c.id in cycle_conn_ids]
            is_shared_segment_artifact = (
                len(cycle_conns) > 0 and
                all((getattr(c, "metadata", {}) or {}).get("shared_segment") for c in cycle_conns)
            )

            if all_switches:
                if is_shared_segment_artifact:
                    # Shared broadcast domain across switches, not a physical loop hazard
                    findings.append(
                        IntelligenceFinding(
                            id=f"find_shared_segment_domain_{'_'.join(cycle_key[:4])}",
                            rule_id="RULE_SHARED_SEGMENT_SWITCH_DOMAIN",
                            title=f"Shared Broadcast Segment Domain: {' ↔ '.join(cycle_hostnames[:3])}...",
                            description=(
                                f"Switches {' ↔ '.join(cycle_hostnames)} terminate on a common shared broadcast segment. "
                                f"This pairwise mesh represents a shared network segment rather than an unmanaged physical cable loop."
                            ),
                            severity=FindingSeverity.INFORMATIONAL,
                            category=FindingCategory.LOOPS_AND_LINKS,
                            affected_device_ids=list(cycle_nodes),
                            affected_connection_ids=cycle_conn_ids,
                            evidence=[
                                f"Shared segment mesh across {len(cycle_nodes)} switches",
                                f"Involved connection IDs: {', '.join(cycle_conn_ids)}",
                            ],
                            recommended_remediation="Verify broadcast containment and VLAN tagging on this shared segment.",
                            confidence=FindingConfidence.HIGH,
                        )
                    )
                else:
                    findings.append(
                        IntelligenceFinding(
                            id=f"find_l2_loop_{'_'.join(cycle_key[:4])}",
                            rule_id="RULE_L2_SWITCHING_LOOP_RISK",
                            title=f"Potential Layer 2 Switching Loop: {' → '.join(cycle_hostnames[:3])}...",
                            description=(
                                f"A closed cycle was detected exclusively across Layer 2 switches: "
                                f"{' ↔ '.join(cycle_hostnames)}. Without verified Spanning Tree Protocol (STP) "
                                f"or MLAG configurations, physical loops in Layer 2 networks create catastrophic broadcast storms."
                            ),
                            severity=FindingSeverity.HIGH,
                            category=FindingCategory.LOOPS_AND_LINKS,
                            affected_device_ids=list(cycle_nodes),
                            affected_connection_ids=cycle_conn_ids,
                            evidence=[
                                f"Cycle path: {' → '.join(cycle_hostnames)} → {cycle_hostnames[0]}",
                                f"Participating devices: {len(cycle_nodes)} Layer 2 switches",
                                f"Involved connection IDs: {', '.join(cycle_conn_ids)}",
                            ],
                            recommended_remediation=(
                                f"Verify that Spanning Tree Protocol (STP/RSTP/MSTP) is active with designated Root Bridges, "
                                f"or break the loop using LACP EtherChannels."
                            ),
                            confidence=FindingConfidence.HIGH,
                        )
                    )

            elif has_routers:
                # Routed mesh: inform user this is beneficial routed redundancy
                findings.append(
                    IntelligenceFinding(
                        id=f"find_l3_mesh_{'_'.join(cycle_key[:4])}",
                        rule_id="RULE_L3_ROUTED_MESH_CYCLE",
                        title=f"Redundant Routed Mesh: {' ↔ '.join(cycle_hostnames[:3])}...",
                        description=(
                            f"A closed loop was detected across routed devices: {' ↔ '.join(cycle_hostnames)}. "
                            f"In Layer 3 networks, mesh cycles provide multi-path redundancy and failover. "
                            f"Dynamic routing protocols (OSPF, EIGRP, BGP) prevent loops via IP TTL and SPF algorithms."
                        ),
                        severity=FindingSeverity.INFORMATIONAL,
                        category=FindingCategory.LOOPS_AND_LINKS,
                        affected_device_ids=list(cycle_nodes),
                        affected_connection_ids=cycle_conn_ids,
                        evidence=[
                            f"Mesh path: {' → '.join(cycle_hostnames)} → {cycle_hostnames[0]}",
                            f"Participating nodes include Layer 3 routers / firewalls",
                        ],
                        recommended_remediation=(
                            f"Ensure dynamic routing protocols (e.g. OSPF) and appropriate interface cost metrics "
                            f"are enabled to take full advantage of multi-path routing."
                        ),
                        confidence=FindingConfidence.HIGH,
                    )
                )

    return findings

