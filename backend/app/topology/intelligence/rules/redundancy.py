"""Redundancy, Articulation Point, and Single-Point-of-Failure (SPOF) Analysis."""
from typing import List, Dict
import networkx as nx

from app.schemas.untm import UNTMTopology, DeviceModel, DeviceRole
from app.schemas.intelligence import (
    IntelligenceFinding,
    FindingSeverity,
    FindingCategory,
    FindingConfidence,
)


def analyze_redundancy(
    topology: UNTMTopology,
    graph: nx.Graph,
    device_map: Dict[str, DeviceModel]
) -> List[IntelligenceFinding]:
    """Analyze single points of failure, articulation points, critical bridges, and bottlenecks."""
    findings: List[IntelligenceFinding] = []

    if len(graph) < 3:
        return findings

    # 1. Articulation Points (Cut Vertices / Single Points of Failure)
    # An articulation point is a vertex whose removal increases the number of connected components.
    # We analyze each connected component of size >= 3.
    for component_nodes in nx.connected_components(graph):
        if len(component_nodes) < 3:
            continue

        subgraph = graph.subgraph(component_nodes)
        art_points = list(nx.articulation_points(subgraph))

        for node_id in art_points:
            dev = device_map.get(node_id)
            if not dev:
                continue

            # Classify severity based on device role
            if dev.device_role in [DeviceRole.ROUTER, DeviceRole.SWITCH_L3, DeviceRole.FIREWALL]:
                sev = FindingSeverity.CRITICAL
            elif dev.device_role in [DeviceRole.SWITCH_L2, DeviceRole.SWITCH]:
                sev = FindingSeverity.HIGH
            else:
                sev = FindingSeverity.MEDIUM

            # Compute impact: test removing this node and seeing resulting components
            temp_sub = subgraph.copy()
            temp_sub.remove_node(node_id)
            separated_components = list(nx.connected_components(temp_sub))

            findings.append(
                IntelligenceFinding(
                    id=f"find_spof_{node_id}",
                    rule_id="RULE_SINGLE_POINT_OF_FAILURE",
                    title=f"Single Point of Failure: {dev.hostname}",
                    description=(
                        f"Device '{dev.hostname}' ({dev.device_role.value}) is a topological articulation point. "
                        f"If this device fails, the network segment will split into {len(separated_components)} "
                        f"disconnected fragments, isolating downstream nodes."
                    ),
                    severity=sev,
                    category=FindingCategory.REDUNDANCY,
                    affected_device_ids=[node_id],
                    evidence=[
                        f"Device ID: '{node_id}', Hostname: '{dev.hostname}', Role: '{dev.device_role.value}'",
                        f"Graph status: Topological articulation point (cut-vertex)",
                        f"Failure impact: Splits network into {len(separated_components)} isolated partitions",
                        f"Directly connected neighbors: {graph.degree(node_id)}",
                    ],
                    recommended_remediation=(
                        f"Deploy a redundant secondary {dev.device_role.value} (e.g. using HSRP/VRRP for routers, "
                        f"or stacked/MLAG switch pairs) and dual-home downstream links."
                    ),
                    confidence=FindingConfidence.HIGH,
                )
            )

    # 2. Critical Bridge Links
    # A bridge is an edge whose removal increases the number of connected components.
    # Exclude leaf links where one endpoint has degree 1 (normal leaf host/printer link).
    for component_nodes in nx.connected_components(graph):
        if len(component_nodes) < 3:
            continue

        subgraph = graph.subgraph(component_nodes)
        bridges = list(nx.bridges(subgraph))

        for u, v in bridges:
            deg_u = graph.degree(u)
            deg_v = graph.degree(v)

            # If both endpoints have degree > 1, this link bridges multi-node clusters!
            if deg_u > 1 and deg_v > 1:
                dev_u = device_map.get(u)
                dev_v = device_map.get(v)
                name_u = dev_u.hostname if dev_u else u
                name_v = dev_v.hostname if dev_v else v

                # Find matching connection IDs
                matching_conn_ids = []
                for conn in topology.connections:
                    dest = conn.destination_device_id or conn.target_device_id
                    if (conn.source_device_id == u and dest == v) or (conn.source_device_id == v and dest == u):
                        matching_conn_ids.append(conn.id)

                findings.append(
                    IntelligenceFinding(
                        id=f"find_bridge_{u}_{v}",
                        rule_id="RULE_CRITICAL_BRIDGE_LINK",
                        title=f"Non-Redundant Inter-Cluster Link: {name_u} ↔ {name_v}",
                        description=(
                            f"The connection between '{name_u}' and '{name_v}' is a topological bridge link. "
                            f"There is no alternate path between their respective network domains. "
                            f"A cable cut or port failure on this link will partition communication between clusters."
                        ),
                        severity=FindingSeverity.HIGH,
                        category=FindingCategory.REDUNDANCY,
                        affected_device_ids=[u, v],
                        affected_connection_ids=matching_conn_ids,
                        evidence=[
                            f"Endpoints: '{name_u}' (degree {deg_u}) and '{name_v}' (degree {deg_v})",
                            f"Graph status: Non-leaf bridge edge",
                            f"Associated connection IDs: {', '.join(matching_conn_ids)}",
                        ],
                        recommended_remediation=(
                            f"Provision a secondary parallel link or establish an alternate routed/switched loop "
                            f"to eliminate the single link dependency."
                        ),
                        confidence=FindingConfidence.HIGH,
                    )
                )

    # 3. Bottleneck Betweenness Centrality
    total_nodes = len(graph)
    if total_nodes >= 5:
        # Check if graph has at least one connected component of size >= 5
        for comp in nx.connected_components(graph):
            if len(comp) >= 5:
                sub = graph.subgraph(comp)
                centralities = nx.betweenness_centrality(sub)
                for node_id, score in centralities.items():
                    if score >= 0.5:
                        dev = device_map.get(node_id)
                        name = dev.hostname if dev else node_id
                        findings.append(
                            IntelligenceFinding(
                                id=f"find_bottleneck_{node_id}",
                                rule_id="RULE_TRAFFIC_BOTTLENECK_NODE",
                                title=f"High Traffic Transit Bottleneck: {name}",
                                description=(
                                    f"Device '{name}' carries {int(score * 100)}% of all shortest paths across its network "
                                    f"partition (betweenness centrality: {score:.2f}). Traffic funnels heavily through this single device."
                                ),
                                severity=FindingSeverity.MEDIUM,
                                category=FindingCategory.REDUNDANCY,
                                affected_device_ids=[node_id],
                                evidence=[
                                    f"Betweenness centrality score: {score:.3f} (>= 0.50 threshold)",
                                    f"Total partition nodes: {len(comp)}",
                                ],
                                recommended_remediation=(
                                    f"Introduce lateral cross-connections between leaf switches or multi-homed links "
                                    f"to bypass '{name}' for inter-subnet transit."
                                ),
                                confidence=FindingConfidence.MEDIUM,
                            )
                        )

    return findings

