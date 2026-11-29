"""Tests for Phase 14.2-14.5 — PNETLab Autonomous Orchestrator, Validation Matrix & Self-Recovery."""
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.integrations.pnetlab.models import PNETLabTemplateInfo
from app.integrations.pnetlab.console import ConsoleCommandResult
from app.integrations.pnetlab.config_deployer import PNETLabConfigDeployResult
from app.schemas.untm import (
    ConnectionModel,
    DeviceModel,
    DeviceRole,
    InterfaceModel,
    UNTMTopology,
)
from app.services.pnetlab_orchestrator import (
    PNETLabAutonomousOrchestrator,
    PNETLabWorkflowStage,
)
from app.topology.understanding import TopologyAmbiguity

api_client = TestClient(app)


def _sample_topology() -> UNTMTopology:
    return UNTMTopology(
        name="AutoCampus",
        devices=[
            DeviceModel(
                id="R1",
                hostname="R1",
                device_role=DeviceRole.ROUTER,
                interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="10.0.12.1", ipv4_prefix_len=30)],
            ),
            DeviceModel(
                id="R2",
                hostname="R2",
                device_role=DeviceRole.ROUTER,
                interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="10.0.12.2", ipv4_prefix_len=30)],
            ),
        ],
        connections=[
            ConnectionModel(
                id="link_1",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="R2",
                destination_interface="Gi0/0",
            )
        ],
    )


def test_01_clarification_checkpoint_and_approval_plan():
    """Verify orchestrator pauses for ambiguities, then produces a full deployment plan awaiting approval."""
    orch = PNETLabAutonomousOrchestrator()
    topo = _sample_topology()
    amb = TopologyAmbiguity(
        id="amb_1",
        category="missing_subnet_mask",
        description="Missing mask",
        question="Confirm mask",
        proposed_interpretation="/30",
        affected_items=["R1", "Gi0/0"],
    )

    run = orch.start_from_topology(topo, lab_name="AutoLab", ambiguities=[amb], require_approval=True)
    assert run.stage == PNETLabWorkflowStage.AWAITING_CLARIFICATION

    resumed = orch.submit_clarification(run.run_id, {"amb_1": "10.0.12.1/30"}, require_approval=True)
    assert resumed.stage == PNETLabWorkflowStage.AWAITING_APPROVAL
    assert resumed.plan_summary is not None
    assert resumed.plan_summary.device_count == 2
    assert resumed.plan_summary.link_count == 1
    assert len(resumed.plan_summary.ip_plan_summary) == 2


def test_02_missing_image_checkpoint():
    """Verify orchestrator pauses in AWAITING_RESOURCES when a required PNETLab template is missing."""
    orch = PNETLabAutonomousOrchestrator()
    topo = _sample_topology()

    mock_client = MagicMock()
    mock_client.is_authenticated = True
    mock_client.nodes.list_available_templates.return_value = [
        PNETLabTemplateInfo(name="vpcs", available=True, device_role="pc_host"),
    ]
    mock_client.nodes.match_device_to_template.return_value = (None, "Missing vios template")

    run = orch.start_from_topology(topo, lab_name="MissingImgLab", pnetlab_client=mock_client, require_approval=True)
    assert run.stage == PNETLabWorkflowStage.AWAITING_RESOURCES
    assert len(run.missing_resources) == 2


def test_03_end_to_end_execution_validation_and_self_recovery():
    """Verify full approved execution: provision -> deploy -> fail first validation -> recover -> PASS."""
    orch = PNETLabAutonomousOrchestrator()
    topo = _sample_topology()

    mock_client = MagicMock()
    mock_client.is_authenticated = True
    mock_client.nodes.list_available_templates.return_value = [
        PNETLabTemplateInfo(name="vios", available=True, device_role="router"),
    ]
    mock_client.nodes.match_device_to_template.return_value = (
        PNETLabTemplateInfo(name="vios", available=True, device_role="router"),
        None,
    )
    mock_client.nodes.create_node.side_effect = ["1", "2"]
    mock_client.deployer.deploy_to_node.return_value = PNETLabConfigDeployResult(
        node_id="1", device_name="R1", success=True, commands_succeeded=4, saved=True
    )

    # First validation: R1 Gi0/0 is administratively down; after recovery: both up + ping PASS
    mock_sess_r1 = MagicMock()
    mock_sess_r2 = MagicMock()
    mock_sess_r1.send_command.side_effect = [
        # Attempt 1: show ip int brief (down) + ping (fail)
        ConsoleCommandResult(command="show ip interface brief", output="Gi0/0 10.0.12.1 YES manual administratively down down"),
        ConsoleCommandResult(command="ping 10.0.12.2", output=".....\nSuccess rate is 0 percent (0/5)"),
        # Attempt 2 after recovery: show ip int brief (up) + ping (pass)
        ConsoleCommandResult(command="show ip interface brief", output="Gi0/0 10.0.12.1 YES manual up up"),
        ConsoleCommandResult(command="ping 10.0.12.2", output="!!!!!\nSuccess rate is 100 percent (5/5)"),
    ]
    mock_sess_r2.send_command.return_value = ConsoleCommandResult(
        command="show ip interface brief", output="Gi0/0 10.0.12.2 YES manual up up"
    )
    mock_client.console.get_session.side_effect = lambda nid, node_name=None: mock_sess_r1 if nid == "1" else mock_sess_r2

    run = orch.start_from_topology(topo, lab_name="RecoveryLab", pnetlab_client=mock_client, require_approval=False)
    assert run.stage == PNETLabWorkflowStage.COMPLETED
    assert len(run.recovery_audit) == 1
    assert run.recovery_audit[0].device == "R1"
    assert all(r.status == "PASS" for r in run.validation_matrix)


def test_04_fastapi_automation_endpoints():
    """Verify /api/pnetlab/automation/interpret/text and /runs/start endpoints."""
    res = api_client.post(
        "/api/pnetlab/automation/interpret/text",
        json={"text": "R1 Gi0/0 192.168.10.1/24\nR1 Gi0/0 <-> R2 Gi0/0", "name": "APITest"},
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["topology"]["devices"]) == 2

    start_res = api_client.post(
        "/api/pnetlab/automation/runs/start",
        json={"topology": data["topology"], "lab_name": "API_Lab", "require_approval": True},
    )
    assert start_res.status_code == 200
    run_data = start_res.json()
    assert run_data["stage"] == "awaiting_approval"
    assert run_data["plan_summary"]["device_count"] == 2


def test_05_unauthenticated_execution_pauses_instead_of_failing():
    """Verify unauthenticated deployment pauses in awaiting_authentication without calling create_lab."""
    orch = PNETLabAutonomousOrchestrator()
    topo = _sample_topology()
    mock_client = MagicMock()
    mock_client.is_authenticated = False

    run = orch.start_from_topology(topo, lab_name="PauseAuthLab", pnetlab_client=mock_client, require_approval=False)
    assert run.stage == PNETLabWorkflowStage.AWAITING_AUTHENTICATION
    assert run.is_active is True
    mock_client.nodes.create_lab.assert_not_called()


def test_06_iol_image_interface_mapping_and_lacp_stp_ssh_compilation():
    """Verify IOL L2/L3 image mapping, Gi0/x->e0/x translation, and LACP/STP/SSH generation."""
    orch = PNETLabAutonomousOrchestrator()
    topo = UNTMTopology(
        name="IOL_Feature_Lab",
        devices=[
            DeviceModel(id="R2", hostname="R2", device_role=DeviceRole.ROUTER, interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="10.0.0.1", ipv4_prefix_len=30)]),
            DeviceModel(id="SW2", hostname="SW2", device_role=DeviceRole.SWITCH_L2, interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
            DeviceModel(id="SW1", hostname="SW1", device_role=DeviceRole.SWITCH_L2, interfaces=[InterfaceModel(id="Gi0/1", name="Gi0/1")]),
        ],
        connections=[
            ConnectionModel(id="l1", source_device_id="R2", source_interface="Gi0/0", destination_device_id="SW2", destination_interface="Gi0/0")
        ],
    )
    run = orch.start_from_topology(
        topo,
        lab_name="IOL_Test",
        objective_text="Configure OSPF, LACP EtherChannel, STP root on SW2, and SSH on R2",
        require_approval=True,
    )
    assert run.stage == PNETLabWorkflowStage.AWAITING_APPROVAL
    assert "e0/0" in " ".join(run.compiled_commands["R2"])
    assert "transport input telnet ssh" in run.compiled_commands["R2"]
    assert "spanning-tree vlan 1 priority 4096" in run.compiled_commands["SW2"]
    assert "channel-group 1 mode active" in run.compiled_commands["SW1"]


def test_07_network_drop_pauses_and_resumes_from_checkpoint():
    """Verify network disconnect pauses in paused_network_issue and resumes without recreating nodes/links."""
    from app.integrations.pnetlab.exceptions import PNETLabConnectionError

    orch = PNETLabAutonomousOrchestrator()
    topo = _sample_topology()

    mock_client = MagicMock()
    mock_client.is_authenticated = True
    mock_client.nodes.list_available_templates.return_value = [
        PNETLabTemplateInfo(name="iol", available=True, device_role="router"),
    ]
    mock_client.nodes.match_device_to_template.return_value = (
        PNETLabTemplateInfo(name="iol", available=True, device_role="router"),
        None,
    )
    # Fail on 2nd node creation due to network drop
    mock_client.nodes.create_node.side_effect = ["1", PNETLabConnectionError("Connection timed out")]

    run = orch.start_from_topology(topo, lab_name="CheckpointLab", pnetlab_client=mock_client, require_approval=False)
    assert run.stage == PNETLabWorkflowStage.PAUSED_NETWORK
    assert run.lab_created is True
    assert run.node_id_map == {"R1": "1"}

    # Network recovers -> resume deployment: must open existing lab and ONLY create R2!
    mock_client.nodes.create_node.side_effect = ["2"]
    mock_client.deployer.deploy_to_node.return_value = PNETLabConfigDeployResult(
        node_id="1", device_name="R1", success=True, commands_succeeded=3, saved=True
    )
    mock_sess_r1 = MagicMock()
    mock_sess_r2 = MagicMock()
    mock_sess_r1.send_command.side_effect = [
        ConsoleCommandResult(command="show ip interface brief", output="e0/0 10.0.12.1 YES manual up up"),
        ConsoleCommandResult(command="ping 10.0.12.2", output="!!!!!\nSuccess rate is 100 percent (5/5)"),
    ]
    mock_sess_r2.send_command.return_value = ConsoleCommandResult(
        command="show ip interface brief", output="e0/0 10.0.12.2 YES manual up up"
    )
    mock_client.console.get_session.side_effect = lambda nid, node_name=None: mock_sess_r1 if nid == "1" else mock_sess_r2

    resumed = orch.execute_approved_deployment(run.run_id, mock_client)
    assert resumed.stage == PNETLabWorkflowStage.COMPLETED
    assert resumed.node_id_map == {"R1": "1", "R2": "2"}
    assert mock_client.nodes.create_lab.call_count == 1
    mock_client.labs.open_lab_session.assert_called_once_with("/CheckpointLab.unl")



