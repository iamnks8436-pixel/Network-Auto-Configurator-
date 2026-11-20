"""Comprehensive Test Suite for Task 05: Network Topology Intelligence Engine."""
import copy
import io
import pytest
from app.schemas.untm import (
    UNTMTopology,
    DeviceModel,
    DeviceRole,
    InterfaceModel,
    ConnectionModel,
    LinkType,
)
from app.schemas.intelligence import FindingSeverity, FindingCategory
from app.topology.intelligence.analyzer import TopologyIntelligenceEngine
from app.topology.intelligence.health_score import compute_health_score
from app.importers.pnetlab_parser import PNETLabParser
from tests.test_pnetlab_parser import SAMPLE_MULTI_DEVICE_UNL



def create_base_topology(num_devices: int = 2) -> UNTMTopology:
    """Helper to construct a simple valid topology."""
    devs = []
    for i in range(1, num_devices + 1):
        devs.append(
            DeviceModel(
                id=f"dev_{i}",
                hostname=f"R{i}",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="eth0", name="GigabitEthernet0/0"),
                    InterfaceModel(id="eth1", name="GigabitEthernet0/1"),
                ],
            )
        )
    conns = []
    if num_devices >= 2:
        conns.append(
            ConnectionModel(
                id="c1",
                source_device_id="dev_1",
                source_interface="GigabitEthernet0/0",
                destination_device_id="dev_2",
                destination_interface="GigabitEthernet0/0",
            )
        )
    return UNTMTopology(name="Test Topology", devices=devs, connections=conns)


# --- 1. Simple Two-Router Topology ---
def test_1_simple_two_router_topology():
    topo = create_base_topology(2)
    engine = TopologyIntelligenceEngine(topo, project_id="p1")
    report = engine.analyze()

    assert report.device_count == 2
    assert report.connection_count == 1
    assert report.analysis_status == "completed"
    assert report.overall_health_score > 0
    assert report.score_breakdown.rating in ["optimal", "good", "needs_review"]


# --- 2. Isolated Device Detection ---
def test_2_isolated_device_detection():
    topo = create_base_topology(2)
    # Add an isolated device
    topo.devices.append(
        DeviceModel(
            id="isolated_1",
            hostname="Orphan-Router",
            device_role=DeviceRole.ROUTER,
            interfaces=[],
        )
    )
    engine = TopologyIntelligenceEngine(topo, project_id="p2")
    report = engine.analyze()

    isolated_findings = [f for f in report.findings if f.rule_id == "RULE_ISOLATED_DEVICE"]
    assert len(isolated_findings) == 1
    assert "isolated_1" in isolated_findings[0].affected_device_ids
    assert isolated_findings[0].severity == FindingSeverity.CRITICAL


# --- 3. Disconnected Network Components ---
def test_3_disconnected_network_components():
    # Island 1: R1 <-> R2
    topo = create_base_topology(2)
    # Island 2: R3 <-> R4
    topo.devices.append(DeviceModel(id="dev_3", hostname="R3", device_role=DeviceRole.ROUTER))
    topo.devices.append(DeviceModel(id="dev_4", hostname="R4", device_role=DeviceRole.ROUTER))
    topo.connections.append(
        ConnectionModel(
            id="c2",
            source_device_id="dev_3",
            source_interface="eth0",
            destination_device_id="dev_4",
            destination_interface="eth0",
        )
    )
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    partition_findings = [f for f in report.findings if f.rule_id == "RULE_PARTITIONED_TOPOLOGY"]
    assert len(partition_findings) == 1
    assert partition_findings[0].severity == FindingSeverity.CRITICAL


# --- 4. Unconnected Interfaces ---
def test_4_unconnected_interfaces():
    topo = create_base_topology(2)
    # Give R1 a bunch of unused ports
    topo.devices[0].interfaces.extend([
        InterfaceModel(id="eth2", name="GigabitEthernet0/2"),
        InterfaceModel(id="eth3", name="GigabitEthernet0/3"),
    ])
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    unconnected_findings = [f for f in report.findings if f.rule_id == "RULE_UNCONNECTED_INTERFACES"]
    assert len(unconnected_findings) >= 1
    assert "dev_1" in unconnected_findings[0].affected_device_ids


# --- 5. Invalid Connection Endpoints ---
def test_5_invalid_connection_endpoints():
    topo = create_base_topology(2)
    # Add connection pointing to non-existent dev_999
    topo.connections.append(
        ConnectionModel(
            id="c_broken",
            source_device_id="dev_1",
            source_interface="GigabitEthernet0/1",
            destination_device_id="dev_nonexistent_999",
            destination_interface="GigabitEthernet0/0",
        )
    )
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    invalid_ep = [f for f in report.findings if f.rule_id == "RULE_INVALID_DEVICE_ENDPOINT"]
    assert len(invalid_ep) >= 1
    assert invalid_ep[0].severity == FindingSeverity.CRITICAL


# --- 6. Duplicate Connections (Unbundled parallel links) ---
def test_6_duplicate_connections():
    topo = create_base_topology(2)
    # Add second parallel link between dev_1 and dev_2
    topo.connections.append(
        ConnectionModel(
            id="c_parallel",
            source_device_id="dev_1",
            source_interface="GigabitEthernet0/1",
            destination_device_id="dev_2",
            destination_interface="GigabitEthernet0/1",
        )
    )
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    dup_findings = [f for f in report.findings if f.rule_id == "RULE_UNBUNDLED_PARALLEL_LINKS"]
    assert len(dup_findings) == 1
    assert dup_findings[0].severity == FindingSeverity.MEDIUM
    assert "c1" in dup_findings[0].affected_connection_ids
    assert "c_parallel" in dup_findings[0].affected_connection_ids


# --- 7. Graph Cycle Detection ---
def test_7_graph_cycle_detection():
    # 3 routers in a ring: R1-R2-R3-R1
    topo = create_base_topology(3)
    topo.connections = [
        ConnectionModel(id="c1", source_device_id="dev_1", destination_device_id="dev_2"),
        ConnectionModel(id="c2", source_device_id="dev_2", destination_device_id="dev_3"),
        ConnectionModel(id="c3", source_device_id="dev_3", destination_device_id="dev_1"),
    ]
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    # Should detect routed mesh cycle
    mesh_findings = [f for f in report.findings if f.rule_id == "RULE_L3_ROUTED_MESH_CYCLE"]
    assert len(mesh_findings) == 1
    assert mesh_findings[0].severity == FindingSeverity.INFORMATIONAL


# --- 8. Potential L2 Loop Classification ---
def test_8_potential_l2_loop_classification():
    # 3 switches in a ring without LACP/STP: SW1-SW2-SW3-SW1
    sws = [
        DeviceModel(id="sw1", hostname="SW1", device_role=DeviceRole.SWITCH_L2),
        DeviceModel(id="sw2", hostname="SW2", device_role=DeviceRole.SWITCH_L2),
        DeviceModel(id="sw3", hostname="SW3", device_role=DeviceRole.SWITCH_L2),
    ]
    conns = [
        ConnectionModel(id="c1", source_device_id="sw1", destination_device_id="sw2"),
        ConnectionModel(id="c2", source_device_id="sw2", destination_device_id="sw3"),
        ConnectionModel(id="c3", source_device_id="sw3", destination_device_id="sw1"),
    ]
    topo = UNTMTopology(name="L2 Ring", devices=sws, connections=conns)
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    l2_loops = [f for f in report.findings if f.rule_id == "RULE_L2_SWITCHING_LOOP_RISK"]
    assert len(l2_loops) == 1
    assert l2_loops[0].severity == FindingSeverity.HIGH


# --- 9. Articulation Point Detection ---
def test_9_articulation_point_detection():
    # Linear topology: R1 <-> SW_CORE <-> R2
    devs = [
        DeviceModel(id="r1", hostname="R1", device_role=DeviceRole.ROUTER),
        DeviceModel(id="sw_core", hostname="SW-Core", device_role=DeviceRole.SWITCH_L2),
        DeviceModel(id="r2", hostname="R2", device_role=DeviceRole.ROUTER),
    ]
    conns = [
        ConnectionModel(id="c1", source_device_id="r1", destination_device_id="sw_core"),
        ConnectionModel(id="c2", source_device_id="sw_core", destination_device_id="r2"),
    ]
    topo = UNTMTopology(name="Linear SPOF", devices=devs, connections=conns)
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    spof = [f for f in report.findings if f.rule_id == "RULE_SINGLE_POINT_OF_FAILURE"]
    assert len(spof) == 1
    assert "sw_core" in spof[0].affected_device_ids


# --- 10. Single-Point-of-Failure Analysis (Impact Calculation) ---
def test_10_single_point_of_failure_analysis():
    # Tree topology where Root is SPOF
    devs = [
        DeviceModel(id="root", hostname="Core-Switch", device_role=DeviceRole.SWITCH_L3),
        DeviceModel(id="leaf1", hostname="Dist-1", device_role=DeviceRole.SWITCH_L2),
        DeviceModel(id="leaf2", hostname="Dist-2", device_role=DeviceRole.SWITCH_L2),
        DeviceModel(id="leaf3", hostname="Dist-3", device_role=DeviceRole.SWITCH_L2),
    ]
    conns = [
        ConnectionModel(id="c1", source_device_id="root", destination_device_id="leaf1"),
        ConnectionModel(id="c2", source_device_id="root", destination_device_id="leaf2"),
        ConnectionModel(id="c3", source_device_id="root", destination_device_id="leaf3"),
    ]
    topo = UNTMTopology(name="Star SPOF", devices=devs, connections=conns)
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    spof = [f for f in report.findings if f.rule_id == "RULE_SINGLE_POINT_OF_FAILURE" and "root" in f.affected_device_ids]
    assert len(spof) == 1
    assert spof[0].severity == FindingSeverity.CRITICAL
    # Evidence mentions impact splits into 3 partitions
    assert any("3 isolated partitions" in ev for ev in spof[0].evidence)


# --- 11. Unknown Device Roles ---
def test_11_unknown_device_roles():
    topo = create_base_topology(2)
    topo.devices.append(
        DeviceModel(id="unknown_box", hostname="MysteryNode", device_role=DeviceRole.UNKNOWN)
    )
    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    unknown_findings = [f for f in report.findings if f.rule_id == "RULE_UNKNOWN_DEVICE_ROLE"]
    assert len(unknown_findings) == 1
    assert "unknown_box" in unknown_findings[0].affected_device_ids


# --- 12. Empty Topology ---
def test_12_empty_topology():
    empty_topo = UNTMTopology(name="Empty", devices=[], connections=[])
    engine = TopologyIntelligenceEngine(empty_topo)
    report = engine.analyze()

    assert report.device_count == 0
    assert report.overall_health_score == 0
    assert report.analysis_status == "empty_topology"
    assert len(report.findings) == 0
    assert len(report.recommendations) > 0


# --- 13. Invalid Topology (Missing attributes handled gracefully) ---
def test_13_invalid_topology():
    # Dict with invalid structures
    raw = {
        "name": "Malformed Dict",
        "devices": [{"id": "d1", "name": "Node1"}],
        "connections": [{"id": "c1", "source_device_id": "d1", "target_device_id": "d2"}],
    }
    engine = TopologyIntelligenceEngine(raw)
    report = engine.analyze()
    assert report.analysis_status in ["completed", "partial"]


# --- 14. Missing Project Endpoint (404) ---
def test_14_missing_project(client):
    resp = client.post("/api/projects/nonexistent-uuid-999999/analyze")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


# --- 15. Health Score Calculation Methodology ---
def test_15_health_score_calculation():
    # Test formula directly
    from app.schemas.intelligence import IntelligenceFinding, FindingConfidence

    f1 = IntelligenceFinding(
        id="f1", rule_id="R1", title="T1", description="D1",
        severity=FindingSeverity.CRITICAL, category=FindingCategory.CONNECTIVITY,
        recommended_remediation="Fix it", confidence=FindingConfidence.HIGH
    )
    f2 = IntelligenceFinding(
        id="f2", rule_id="R2", title="T2", description="D2",
        severity=FindingSeverity.HIGH, category=FindingCategory.REDUNDANCY,
        recommended_remediation="Fix it", confidence=FindingConfidence.HIGH
    )
    # Base 100 - 25 (critical) - 15 (high) = 60
    score, breakdown = compute_health_score([f1, f2], device_count=4, connection_count=3)
    assert score == 60
    assert breakdown.total_deductions == 40
    assert breakdown.deductions_by_severity["critical"] == 25
    assert breakdown.deductions_by_severity["high"] == 15
    assert breakdown.rating == "needs_review"


# --- 16. Duplicate Finding Prevention ---
def test_16_duplicate_finding_prevention():
    from app.schemas.intelligence import IntelligenceFinding, FindingConfidence

    # Two identical findings for the same rule & devices
    f1 = IntelligenceFinding(
        id="f1", rule_id="R_SAME", title="T1", description="D1",
        severity=FindingSeverity.CRITICAL, category=FindingCategory.CONNECTIVITY,
        affected_device_ids=["d1", "d2"],
        recommended_remediation="Fix", confidence=FindingConfidence.HIGH
    )
    f2 = IntelligenceFinding(
        id="f2", rule_id="R_SAME", title="T1", description="D1",
        severity=FindingSeverity.CRITICAL, category=FindingCategory.CONNECTIVITY,
        affected_device_ids=["d2", "d1"],  # reversed order
        recommended_remediation="Fix", confidence=FindingConfidence.HIGH
    )
    score, breakdown = compute_health_score([f1, f2], device_count=3, connection_count=2)
    # Should only deduct 25 once, not 50
    assert score == 75
    assert breakdown.total_deductions == 25


# --- 17. Evidence Correctness ---
def test_17_evidence_correctness():
    topo = create_base_topology(2)
    topo.devices[0].hostname = "HQ-Border-Router"
    topo.devices[1].hostname = "Branch-Edge-Router"
    topo.connections[0].id = "c_hq_branch"

    engine = TopologyIntelligenceEngine(topo)
    report = engine.analyze()

    # In a 2-node graph, every link is a bridge
    bridge_findings = [f for f in report.findings if f.rule_id == "RULE_CRITICAL_BRIDGE_LINK"]
    # Degree of both is 1 so non-leaf bridge is 0; let's check stub infrastructure finding
    stub_findings = [f for f in report.findings if f.rule_id == "RULE_STUB_INFRASTRUCTURE_DEVICE"]
    assert len(stub_findings) >= 1
    assert any("HQ-Border-Router" in ev for ev in stub_findings[0].evidence or stub_findings[1].evidence)


# --- 18. Read-Only Analysis (Preserve DB Integrity) ---
def test_18_read_only_analysis(client):
    proj = client.post("/api/projects", json={"name": "Read-Only Test"}).json()
    p_id = proj["id"]

    # Upload and import a topology
    files = {"file": ("enterprise.unl", io.BytesIO(SAMPLE_MULTI_DEVICE_UNL.encode("utf-8")), "application/xml")}
    upload = client.post(f"/api/projects/{p_id}/uploads", files=files).json()
    client.post(f"/api/projects/{p_id}/uploads/{upload['id']}/import")

    # Fetch project before analysis
    proj_before = client.get(f"/api/projects/{p_id}").json()

    # Run analysis
    analysis_resp = client.post(f"/api/projects/{p_id}/analyze")
    assert analysis_resp.status_code == 200

    # Fetch project after analysis
    proj_after = client.get(f"/api/projects/{p_id}").json()

    # Exact equality of topology data & counts
    assert proj_before["topology_data"] == proj_after["topology_data"]
    assert proj_before["device_count"] == proj_after["device_count"]
    assert proj_before["connection_count"] == proj_after["connection_count"]


# --- 19. Existing PNETLab Imported Topology Analysis ---
def test_19_existing_pnetlab_imported_topology():
    parse_result = PNETLabParser.parse(SAMPLE_MULTI_DEVICE_UNL)
    engine = TopologyIntelligenceEngine(parse_result.topology, project_id="pnetlab_multi")
    report = engine.analyze()

    assert report.device_count == 5
    assert report.connection_count >= 3
    assert report.overall_health_score > 0
    assert len(report.findings) > 0
    assert len(report.recommendations) > 0


# --- 20. API Integration (End-to-End POST /api/projects/{p_id}/analyze) ---
def test_20_api_integration(client):
    proj = client.post("/api/projects", json={"name": "API Intelligence Integration"}).json()
    p_id = proj["id"]

    # Upload multi-device UNL
    files = {"file": ("multi.unl", io.BytesIO(SAMPLE_MULTI_DEVICE_UNL.encode("utf-8")), "application/xml")}
    upload = client.post(f"/api/projects/{p_id}/uploads", files=files).json()
    client.post(f"/api/projects/{p_id}/uploads/{upload['id']}/import")

    # Analyze via API
    resp = client.post(f"/api/projects/{p_id}/analyze")
    assert resp.status_code == 200
    report = resp.json()

    assert report["project_id"] == p_id
    assert "analysis_timestamp" in report
    assert report["analysis_status"] == "completed"
    assert report["device_count"] == 5
    assert report["overall_health_score"] >= 0
    assert "score_breakdown" in report
    assert "findings" in report
    assert len(report["recommendations"]) >= 1
