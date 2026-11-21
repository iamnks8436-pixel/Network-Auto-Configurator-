"""Unit and integration tests for Task 12 Autonomous Network Engineer Core."""
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.schemas.autonomous import (
    AutonomousState,
    AutonomyMode,
    TechnologyFeature,
    NetworkObjectiveRequest,
    CLIVerificationCheck,
    DiagnosticFinding,
    RepairAction,
)
from app.schemas.untm import UNTMTopology, DeviceModel, ConnectionModel, InterfaceModel, DeviceRole
from app.models.project import Project
from app.services.intent_engine import intent_engine
from app.services.design_engine import design_engine
from app.services.configuration_compiler import configuration_compiler, BaseConfigurationProvider
from app.services.verification_engine import verification_engine
from app.services.diagnosis_engine import diagnosis_engine
from app.services.repair_engine import repair_engine
from app.services.deployment_orchestrator import deployment_orchestrator
from app.integrations.packet_tracer.capability_registry import capability_registry


@pytest.fixture
def sample_topology() -> UNTMTopology:
    """Fixture providing a verified 3-router, 2-switch, 2-host UNTM topology."""
    return UNTMTopology(
        name="Enterprise Lab",
        devices=[
            DeviceModel(
                id="r1",
                hostname="R1",
                device_role=DeviceRole.ROUTER,
                model="CISCO2911",
                interfaces=[
                    InterfaceModel(id="g00", name="GigabitEthernet0/0"),
                    InterfaceModel(id="g01", name="GigabitEthernet0/1"),
                ],
            ),
            DeviceModel(
                id="r2",
                hostname="R2",
                device_role=DeviceRole.ROUTER,
                model="CISCO2911",
                interfaces=[
                    InterfaceModel(id="g00", name="GigabitEthernet0/0"),
                    InterfaceModel(id="g01", name="GigabitEthernet0/1"),
                ],
            ),
            DeviceModel(
                id="sw1",
                hostname="SW1",
                device_role=DeviceRole.SWITCH_L2,
                model="2960-24TT",
                interfaces=[
                    InterfaceModel(id="f01", name="FastEthernet0/1"),
                    InterfaceModel(id="f02", name="FastEthernet0/2"),
                ],
            ),
            DeviceModel(
                id="pc1",
                hostname="PC1",
                device_role=DeviceRole.PC_HOST,
                model="PC-PT",
                interfaces=[
                    InterfaceModel(id="f0", name="FastEthernet0"),
                ],
            ),
        ],
        connections=[
            ConnectionModel(
                id="c1",
                source_device_id="r1",
                source_interface="GigabitEthernet0/0",
                destination_device_id="r2",
                destination_interface="GigabitEthernet0/0",
            ),
            ConnectionModel(
                id="c2",
                source_device_id="r1",
                source_interface="GigabitEthernet0/1",
                destination_device_id="sw1",
                destination_interface="FastEthernet0/1",
            ),
            ConnectionModel(
                id="c3",
                source_device_id="sw1",
                source_interface="FastEthernet0/2",
                destination_device_id="pc1",
                destination_interface="FastEthernet0",
            ),
        ],
    )


@pytest.fixture
def test_project(db_session, sample_topology):
    """Fixture creating a saved test project in the test database."""
    proj = Project(
        name="Test Autonomous Lab",
        topology_data=sample_topology.model_dump(mode="json"),
        status="imported",
        device_count=4,
        connection_count=3,
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)
    return proj


# 1. Intent Engine Tests
def test_intent_engine_ospf_and_vlan_parsing(sample_topology):
    prompt = "Configure OSPF area 0 across routers and set up VLAN 10 and VLAN 20 for departments."
    intent = intent_engine.interpret_intent("p1", prompt, topology=sample_topology)

    assert "OSPF" in intent.detected_protocols
    assert TechnologyFeature.OSPF in intent.required_capabilities
    assert TechnologyFeature.VLAN in intent.required_capabilities
    assert intent.is_deployable is True
    assert len(intent.objectives) >= 3


def test_intent_engine_contradiction_detection():
    # Topology with switches only, asking for OSPF routing
    switch_topo = UNTMTopology(
        name="Switch Only",
        devices=[DeviceModel(id="s1", hostname="SW1", device_role="switch", model="2960-24TT")],
        connections=[],
    )
    intent = intent_engine.interpret_intent("p2", "Configure OSPF routing", topology=switch_topo)
    assert intent.is_deployable is False
    assert len(intent.contradictions) > 0


# 2. Capability Registry Tests
def test_capability_registry_hardware_spec():
    r_cap = capability_registry.get_device_capability("CISCO2911")
    assert r_cap.device_type == "router"
    assert TechnologyFeature.OSPF in r_cap.supported_features
    assert TechnologyFeature.STATIC_ROUTING in r_cap.supported_features
    assert "show ip route" in r_cap.verification_commands.values()

    sw_cap = capability_registry.get_device_capability("2960-24TT")
    assert sw_cap.device_type == "switch"
    assert TechnologyFeature.VLAN in sw_cap.supported_features
    assert TechnologyFeature.OSPF in sw_cap.unsupported_features


def test_capability_registry_audit(sample_topology):
    report = capability_registry.audit_topology_capabilities(
        "p1", sample_topology, [TechnologyFeature.STATIC_ROUTING, TechnologyFeature.VLAN]
    )
    assert report.is_compatible is True
    assert "r1" in report.device_capabilities


# 3. Network Design Engine Tests
def test_design_engine_generation(sample_topology):
    intent = intent_engine.interpret_intent("p1", "Deploy static routing", topology=sample_topology)
    design = design_engine.generate_design("p1", intent, sample_topology)

    assert design.project_id == "p1"
    assert design.routing.protocol == "STATIC"
    assert len(design.subnets) > 0
    assert len(design.dependencies) > 0
    assert "PC1" in design.gateway_assignments


# 4. Configuration Compiler Tests
def test_configuration_compiler_dependency_ordering(sample_topology):
    intent = intent_engine.interpret_intent("p1", "Deploy static routing with VLAN", topology=sample_topology)
    design = design_engine.generate_design("p1", intent, sample_topology)
    plan = configuration_compiler.compile_plan("p1", design, sample_topology)

    assert plan.total_operations > 0
    assert plan.is_validated is True

    # Verify switching operations precede routing operations
    op_techs = [op.technology for op in plan.operations]
    if TechnologyFeature.VLAN in op_techs and TechnologyFeature.STATIC_ROUTING in op_techs:
        first_vlan = op_techs.index(TechnologyFeature.VLAN)
        last_static = len(op_techs) - 1 - op_techs[::-1].index(TechnologyFeature.STATIC_ROUTING)
        assert first_vlan < last_static


# 5. Verification Engine Tests
def test_verification_engine_parsing():
    sample_show_ip_brief = """
    Interface              IP-Address      OK? Method Status                Protocol
    GigabitEthernet0/0     10.0.1.1        YES manual up                    up
    GigabitEthernet0/1     192.168.1.1     YES manual up                    up
    GigabitEthernet0/2     unassigned      YES unset  administratively down down
    """
    parsed = verification_engine.parse_ip_interface_brief(sample_show_ip_brief)
    assert "GigabitEthernet0/0" in parsed
    assert parsed["GigabitEthernet0/0"]["is_up"] is True
    assert parsed["GigabitEthernet0/2"]["is_up"] is False

    sample_show_route = """
    Codes: L - local, C - connected, S - static
    C    10.0.1.0/30 is directly connected, GigabitEthernet0/0
    S    192.168.20.0/24 [1/0] via 10.0.1.2
    """
    routes = verification_engine.parse_ip_route(sample_show_route)
    assert len(routes) == 2
    assert routes[1]["type"] == "S"
    assert routes[1]["next_hop"] == "10.0.1.2"


# 6. Diagnosis Engine Tests
def test_diagnosis_engine_facts_vs_hypotheses(sample_topology):
    checks = [
        CLIVerificationCheck(
            check_id="c1",
            device_name="R1",
            command="show ip interface brief",
            passed=False,
            discrepancies=["Interface GigabitEthernet0/0 has IP 10.0.1.1 but status is 'down/down'"],
        )
    ]
    failed_pings = [
        {"source_device": "PC1", "destination_device": "Server-02", "loss_percent": 100.0}
    ]
    intent = intent_engine.interpret_intent("p1", "Test", topology=sample_topology)
    design = design_engine.generate_design("p1", intent, sample_topology)

    findings = diagnosis_engine.diagnose(checks, failed_pings, design)
    assert len(findings) == 2

    # The interface down discrepancy is a confirmed cause
    confirmed = [f for f in findings if f.is_confirmed]
    assert len(confirmed) == 1
    assert confirmed[0].failed_objective == "INTERFACE_STATUS_UP"

    # The 100% loss ping is classified as a hypothesis
    hypotheses = [f for f in findings if not f.is_confirmed]
    assert len(hypotheses) == 1


# 7. Repair Engine Tests
def test_repair_engine_safety_and_bounded_limits(sample_topology):
    findings = [
        DiagnosticFinding(
            finding_id="f1",
            target_device="R1",
            failed_objective="INTERFACE_STATUS_UP",
            symptom="Interface down",
            is_confirmed=True,
            root_cause="Shutdown interface",
            evidence="Interface GigabitEthernet0/0 status is down/down",
            suggested_correction="Issue no shutdown",
            confidence_percent=100.0,
        )
    ]
    intent = intent_engine.interpret_intent("p1", "Test", topology=sample_topology)
    design = design_engine.generate_design("p1", intent, sample_topology)

    # Attempt 1: Valid repair planned
    actions = repair_engine.plan_repairs(findings, design, attempt_number=1, max_attempts=2)
    assert len(actions) == 1
    assert "no shutdown" in actions[0].commands[2]
    assert actions[0].is_safe is True

    # Attempt 3: Exceeds max_attempts (bounded limit) -> returns empty
    bounded = repair_engine.plan_repairs(findings, design, attempt_number=3, max_attempts=2)
    assert len(bounded) == 0

    # Safety check on destructive commands
    assert repair_engine.is_safe_repair(["interface Gig0/0", "no shutdown"]) is True
    assert repair_engine.is_safe_repair(["no spanning-tree vlan 1"]) is False
    assert repair_engine.is_safe_repair(["write erase"]) is False


# 8. Deployment Orchestrator State Transitions
def test_deployment_orchestrator_plan_only_mode(db_session, test_project):
    req = NetworkObjectiveRequest(
        project_id=test_project.id,
        objective_text="Deploy static routing",
        autonomy_mode=AutonomyMode.PLAN_ONLY,
    )
    status = deployment_orchestrator.start_autonomous_deployment(req, db_session)
    assert status.autonomy_mode == AutonomyMode.PLAN_ONLY
    assert status.state in (AutonomousState.CREATED, AutonomousState.INTERPRETING_INTENT)

    # Status query
    polled = deployment_orchestrator.get_status(status.deployment_id)
    assert polled is not None
    assert polled.project_id == test_project.id


def test_deployment_orchestrator_approval_flow(db_session, test_project):
    req = NetworkObjectiveRequest(
        project_id=test_project.id,
        objective_text="Deploy OSPF routing",
        autonomy_mode=AutonomyMode.APPROVAL_REQUIRED,
    )
    status = deployment_orchestrator.start_autonomous_deployment(req, db_session)
    assert status.autonomy_mode == AutonomyMode.APPROVAL_REQUIRED

    # Cancel deployment
    cancelled = deployment_orchestrator.cancel_deployment(status.deployment_id)
    assert cancelled is True
    assert deployment_orchestrator.get_status(status.deployment_id).state == AutonomousState.CANCELLED


# 9. API Endpoints Test
def test_autonomous_api_endpoints(client: TestClient, test_project):
    # 1. Interpret
    res_int = client.post(
        "/api/autonomous/interpret",
        json={"project_id": test_project.id, "objective_text": "Configure static routing"},
    )
    assert res_int.status_code == 200
    int_data = res_int.json()
    assert "STATIC" in int_data["detected_protocols"]

    # 2. Capabilities
    res_cap = client.get(f"/api/autonomous/capabilities/{test_project.id}")
    assert res_cap.status_code == 200
    cap_data = res_cap.json()
    assert "device_capabilities" in cap_data

    # 3. Design
    res_des = client.post(
        "/api/autonomous/design",
        json={"project_id": test_project.id, "objective_text": "Configure static routing"},
    )
    assert res_des.status_code == 200
    des_data = res_des.json()
    assert "subnets" in des_data

    # 4. Plan
    res_plan = client.post(
        "/api/autonomous/plan",
        json={"project_id": test_project.id, "objective_text": "Configure static routing"},
    )
    assert res_plan.status_code == 200
    plan_data = res_plan.json()
    assert "operations" in plan_data

    # 5. Deploy (PLAN_ONLY)
    res_dep = client.post(
        "/api/autonomous/deploy",
        json={
            "project_id": test_project.id,
            "objective_text": "Configure static routing",
            "autonomy_mode": "PLAN_ONLY",
        },
    )
    assert res_dep.status_code == 200
    dep_data = res_dep.json()
    dep_id = dep_data["deployment_id"]

    # 6. Status & Logs
    res_st = client.get(f"/api/autonomous/status/{dep_id}")
    assert res_st.status_code == 200
    res_logs = client.get(f"/api/autonomous/logs/{dep_id}")
    assert res_logs.status_code == 200
