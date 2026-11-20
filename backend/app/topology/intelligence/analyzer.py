"""Topology Intelligence Engine Orchestrator."""
from collections import Counter
from typing import Dict, List, Optional, Union, Any
import networkx as nx

from app.schemas.untm import UNTMTopology, DeviceModel
from app.schemas.intelligence import (
    TopologyIntelligenceReport,
    IntelligenceFinding,
    FindingSeverity,
    HealthScoreBreakdown,
)
from app.topology.intelligence.health_score import compute_health_score
from app.topology.intelligence.rules.connectivity import analyze_connectivity
from app.topology.intelligence.rules.redundancy import analyze_redundancy
from app.topology.intelligence.rules.loops import analyze_loops_and_connections
from app.topology.intelligence.rules.interfaces import analyze_interfaces
from app.topology.intelligence.rules.design import analyze_design
from app.core.logging import logger


class TopologyIntelligenceEngine:
    """Orchestrates deterministic graph and rule-based intelligence analysis on UNTM topologies."""

    def __init__(self, topology: Union[UNTMTopology, Dict[str, Any]], project_id: str = "project_default"):
        if isinstance(topology, dict):
            self.topology = UNTMTopology.model_validate(topology)
        else:
            self.topology = topology

        self.project_id = project_id
        self.device_map: Dict[str, DeviceModel] = {d.id: d for d in self.topology.devices}
        self.graph = self._build_networkx_graph()

    def _build_networkx_graph(self) -> nx.Graph:
        """Construct an undirected NetworkX graph from the topology representation."""
        G = nx.Graph()

        # Add all devices as nodes
        for dev in self.topology.devices:
            G.add_node(dev.id, role=dev.device_role.value, hostname=dev.hostname)

        # Add connections as edges
        for conn in self.topology.connections:
            dest = conn.destination_device_id or conn.target_device_id
            if conn.source_device_id and dest:
                # Add edge even if device is missing to let graph analysis handle connectivity,
                # but ensure endpoints exist in graph
                if conn.source_device_id in self.device_map and dest in self.device_map:
                    G.add_edge(conn.source_device_id, dest, conn_id=conn.id, link_type=str(conn.link_type))

        return G

    def analyze(self) -> TopologyIntelligenceReport:
        """Run full deterministic intelligence analysis suite."""
        dev_count = len(self.topology.devices)
        conn_count = len(self.topology.connections)

        # Handle empty topology
        if dev_count == 0:
            score, breakdown = compute_health_score([], 0, 0)
            return TopologyIntelligenceReport(
                project_id=self.project_id,
                analysis_status="empty_topology",
                device_count=0,
                connection_count=0,
                overall_health_score=score,
                score_breakdown=breakdown,
                findings_by_severity={"critical": 0, "high": 0, "medium": 0, "low": 0, "informational": 0},
                findings=[],
                recommendations=["Upload a PNETLab .unl file or draw devices on the canvas to begin topology analysis."],
                analysis_limitations=[
                    "No devices present to analyze. Create or import a network topology first."
                ],
            )

        findings: List[IntelligenceFinding] = []

        # 1. Connectivity Analysis
        findings.extend(analyze_connectivity(self.topology, self.graph, self.device_map))

        # 2. Redundancy & SPOF Analysis
        findings.extend(analyze_redundancy(self.topology, self.graph, self.device_map))

        # 3. Loops, L2 hazards, and link duplicates
        findings.extend(analyze_loops_and_connections(self.topology, self.graph, self.device_map))

        # 4. Interface and endpoint consistency
        findings.extend(analyze_interfaces(self.topology, self.graph, self.device_map))

        # 5. Design and role relationships
        findings.extend(analyze_design(self.topology, self.graph, self.device_map))

        # Deduplicate findings
        unique_findings: List[IntelligenceFinding] = []
        seen_ids = set()
        for f in findings:
            if f.id not in seen_ids:
                seen_ids.add(f.id)
                unique_findings.append(f)

        # Compute deterministic health score
        score, score_breakdown = compute_health_score(unique_findings, dev_count, conn_count)

        # Count findings by severity
        severity_counts = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "informational": 0,
        }
        for f in unique_findings:
            sev_key = f.severity.value.lower()
            if sev_key in severity_counts:
                severity_counts[sev_key] += 1

        # Synthesize top actionable recommendations
        recommendations: List[str] = []
        # Sort findings by severity priority: critical -> high -> medium -> low
        sev_priority = {
            FindingSeverity.CRITICAL: 0,
            FindingSeverity.HIGH: 1,
            FindingSeverity.MEDIUM: 2,
            FindingSeverity.LOW: 3,
            FindingSeverity.INFORMATIONAL: 4,
        }
        sorted_findings = sorted(unique_findings, key=lambda x: sev_priority.get(x.severity, 99))
        for f in sorted_findings:
            if f.severity in [FindingSeverity.CRITICAL, FindingSeverity.HIGH, FindingSeverity.MEDIUM]:
                rec = f"{f.title}: {f.recommended_remediation}"
                if rec not in recommendations:
                    recommendations.append(rec)
            if len(recommendations) >= 6:
                break

        if not recommendations and unique_findings:
            for f in sorted_findings[:3]:
                recommendations.append(f"{f.title}: {f.recommended_remediation}")
        elif not recommendations:
            recommendations.append("Topology satisfies all foundational structural hygiene and redundancy checks.")

        analysis_limitations = [
            "Graph analysis evaluates topological structure and metadata; it does not simulate live packet forwarding or dynamic protocol state.",
            "Health score reflects structural design hygiene and redundancy; it does not certify hardware vendor compliance or production throughput.",
            "Protocol-specific parameters (such as STP bridge priorities or OSPF area boundaries) require verified configuration attributes.",
        ]

        logger.info(
            f"Intelligence analysis completed for project '{self.project_id}': score={score}, {len(unique_findings)} findings."
        )

        return TopologyIntelligenceReport(
            project_id=self.project_id,
            analysis_status="completed",
            device_count=dev_count,
            connection_count=conn_count,
            overall_health_score=score,
            score_breakdown=score_breakdown,
            findings_by_severity=severity_counts,
            findings=unique_findings,
            recommendations=recommendations,
            analysis_limitations=analysis_limitations,
        )

