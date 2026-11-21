"""Unit and integration tests for Cisco Packet Tracer automatic network configuration engine (Task 10)."""
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import get_db, SessionLocal
from app.models.project import Project
from app.integrations.packet_tracer.ip_addressing import (
    validate_ipv4,
    validate_subnet_mask,
    cidr_to_netmask,
    netmask_to_cidr,
    get_network_address,
    get_broadcast_address,
    is_network_or_broadcast,
    subnets_overlap,
    generate_topology_addressing_plan,
)
from app.integrations.packet_tracer.ios_command_builder import IOSCommandBuilder
from app.integrations.packet_tracer.routing_builder import RoutingBuilder
from app.integrations.packet_tracer.switch_configuration import SwitchConfigurationPlanner
from app.integrations.packet_tracer.configuration_tracker import PacketTracerConfigurationTracker
from app.integrations.packet_tracer.configuration_planner import PacketTracerConfigurationPlanner
from app.integrations.packet_tracer.configuration_executor import PacketTracerConfigurationExecutor
from app.schemas.packet_tracer import (
    PTMPConfigApplyRequest,
    PTMPDeviceConfigPlan,
    PTMPInterfaceConfigItem,
)


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def test_client():
    return TestClient(app)


# ==============================================================================
# 1. IP Addressing & Subnet Validation Tests
# ==============================================================================

def test_01_ipv4_validation():
    assert validate_ipv4("192.168.1.1") is True
    assert validate_ipv4("10.0.0.1") is True
    assert validate_ipv4("172.16.0.254") is True
    assert validate_ipv4("256.0.0.1") is False
    assert validate_ipv4("127.0.0.1") is False  # Loopback
    assert validate_ipv4("invalid_ip") is False
    assert validate_ipv4("") is False


def test_02_subnet_mask_validation_and_cidr():
    assert validate_subnet_mask("255.255.255.0") is True
    assert validate_subnet_mask("255.255.255.252") is True
    assert validate_subnet_mask("255.255.0.0") is True
    assert validate_subnet_mask("255.0.0.0") is True
    assert validate_subnet_mask("255.255.255.123") is False  # Non-contiguous

    assert cidr_to_netmask(24) == "255.255.255.0"
    assert cidr_to_netmask(30) == "255.255.255.252"
    assert cidr_to_netmask(16) == "255.255.0.0"
    assert netmask_to_cidr("255.255.255.0") == 24
    assert netmask_to_cidr("255.255.255.252") == 30


def test_03_network_broadcast_and_overlap():
    net = get_network_address("192.168.1.50", "255.255.255.0")
    bcast = get_broadcast_address("192.168.1.50", "255.255.255.0")
    assert net == "192.168.1.0"
    assert bcast == "192.168.1.255"

    assert is_network_or_broadcast("192.168.1.0", "255.255.255.0") is True
    assert is_network_or_broadcast("192.168.1.255", "255.255.255.0") is True
    assert is_network_or_broadcast("192.168.1.1", "255.255.255.0") is False

    assert subnets_overlap("192.168.1.0", "255.255.255.0", "192.168.1.128", "255.255.255.128") is True
    assert subnets_overlap("192.168.1.0", "255.255.255.0", "192.168.2.0", "255.255.255.0") is False


def test_04_topology_addressing_plan_generator():
    devices = [
        {"id": "1", "hostname": "R1", "device_role": "router"},
        {"id": "2", "hostname": "R2", "device_role": "router"},
        {"id": "3", "hostname": "PC1", "device_role": "pc_host"},
    ]
    connections = [
        {"source_device_id": "1", "source_interface": "Gi0/0", "destination_device_id": "2", "destination_interface": "Gi0/0"},
        {"source_device_id": "2", "source_interface": "Gi0/1", "destination_device_id": "3", "destination_interface": "eth0"},
    ]
    plan, warnings = generate_topology_addressing_plan(devices, connections)
    assert "1" in plan
    assert "2" in plan
    assert "3" in plan
    # Check R1-R2 P2P subnet
    assert plan["1"]["Gi0/0"]["ip_address"].startswith("10.0.")
    assert plan["2"]["Gi0/0"]["ip_address"].startswith("10.0.")
    assert plan["1"]["Gi0/0"]["network"] == plan["2"]["Gi0/0"]["network"]


# ==============================================================================
# 2. IOS Command Builder Tests
# ==============================================================================

def test_05_ios_router_commands():
    cmds = IOSCommandBuilder.build_router_interface_commands(
        port_name="GigabitEthernet0/0",
        ip_address="192.168.1.1",
        subnet_mask="255.255.255.0",
        description="Uplink to Core",
        no_shutdown=True,
    )
    assert cmds == [
        "interface GigabitEthernet0/0",
        "description Uplink to Core",
        "ip address 192.168.1.1 255.255.255.0",
        "no shutdown",
        "exit",
    ]


def test_06_ios_switch_commands():
    vlan_cmds = IOSCommandBuilder.build_switch_vlan_commands(10, "USERS LAN")
    assert vlan_cmds == ["vlan 10", "name USERS_LAN", "exit"]

    access_cmds = IOSCommandBuilder.build_switch_access_port_commands("FastEthernet0/1", vlan_id=10)
    assert "interface FastEthernet0/1" in access_cmds
    assert "switchport mode access" in access_cmds
    assert "switchport access vlan 10" in access_cmds
    assert "no shutdown" in access_cmds

    trunk_cmds = IOSCommandBuilder.build_switch_trunk_port_commands("GigabitEthernet0/1", native_vlan=1)
    assert "interface GigabitEthernet0/1" in trunk_cmds
    assert "switchport mode trunk" in trunk_cmds

    mgmt_cmds = IOSCommandBuilder.build_switch_management_commands(
        vlan_id=1,
        ip_address="192.168.1.2",
        subnet_mask="255.255.255.0",
        default_gateway="192.168.1.1",
    )
    assert "interface Vlan1" in mgmt_cmds
    assert "ip address 192.168.1.2 255.255.255.0" in mgmt_cmds
    assert "ip default-gateway 192.168.1.1" in mgmt_cmds


def test_07_ios_static_route_and_save_commands():
    routes = [
        {"network": "192.168.20.0", "subnet_mask": "255.255.255.0", "next_hop": "10.0.12.2"},
        {"network": "192.168.30.0", "subnet_mask": "255.255.255.0", "next_hop": "10.0.12.2"},
    ]
    cmds = IOSCommandBuilder.build_static_route_commands(routes)
    assert cmds == [
        "ip route 192.168.20.0 255.255.255.0 10.0.12.2",
        "ip route 192.168.30.0 255.255.255.0 10.0.12.2",
    ]
    assert IOSCommandBuilder.build_save_commands() == ["write memory"]


# ==============================================================================
# 3. Routing Builder & Switch Planner Tests
# ==============================================================================

def test_08_routing_builder_calculation():
    routers = [
        {"id": "1", "hostname": "R1", "device_role": "router"},
        {"id": "2", "hostname": "R2", "device_role": "router"},
        {"id": "3", "hostname": "R3", "device_role": "router"},
    ]
    addressing_plan = {
        "1": {
            "Gi0/0": {"network": "192.168.1.0", "subnet_mask": "255.255.255.0", "ip_address": "192.168.1.1"},
            "Gi0/1": {"network": "10.0.12.0", "subnet_mask": "255.255.255.0", "ip_address": "10.0.12.1"},
        },
        "2": {
            "Gi0/0": {"network": "10.0.12.0", "subnet_mask": "255.255.255.0", "ip_address": "10.0.12.2"},
            "Gi0/1": {"network": "10.0.23.0", "subnet_mask": "255.255.255.0", "ip_address": "10.0.23.2"},
        },
        "3": {
            "Gi0/0": {"network": "10.0.23.0", "subnet_mask": "255.255.255.0", "ip_address": "10.0.23.3"},
            "Gi0/1": {"network": "192.168.30.0", "subnet_mask": "255.255.255.0", "ip_address": "192.168.30.1"},
        },
    }
    connections = [
        {"source_device_id": "1", "source_interface": "Gi0/1", "destination_device_id": "2", "destination_interface": "Gi0/0"},
        {"source_device_id": "2", "source_interface": "Gi0/1", "destination_device_id": "3", "destination_interface": "Gi0/0"},
    ]
    routes = RoutingBuilder.calculate_static_routes(routers, addressing_plan, connections)
    # R1 should have route to 192.168.30.0 via R2 (10.0.12.2)
    r1_routes = routes["1"]
    assert any(r["network"] == "192.168.30.0" and r["next_hop"] == "10.0.12.2" for r in r1_routes)
    # R3 should have route to 192.168.1.0 via R2 (10.0.23.2)
    r3_routes = routes["3"]
    assert any(r["network"] == "192.168.1.0" and r["next_hop"] == "10.0.23.2" for r in r3_routes)


def test_09_switch_configuration_planner():
    switch_dev = {
        "id": "4",
        "hostname": "SW1",
        "device_role": "switch_l2",
        "interfaces": [{"name": "Gi0/0", "vlan_id": 10}],
    }
    connections = [
        {"source_device_id": "4", "source_interface": "Gi0/0", "destination_device_id": "5", "destination_interface": "eth0"},
    ]
    device_lookup = {
        "4": switch_dev,
        "5": {"id": "5", "hostname": "PC1", "device_role": "pc_host"},
    }
    addressing_plan = {
        "4": {"Vlan1": {"ip_address": "192.168.1.2", "subnet_mask": "255.255.255.0", "default_gateway": "192.168.1.1"}}
    }
    resolved_ports = {"4": {"Gi0/0": "GigabitEthernet0/1"}}

    plan = SwitchConfigurationPlanner.plan_switch_configuration(
        switch_dev, connections, device_lookup, addressing_plan, resolved_ports
    )
    assert any(v["vlan_id"] == 10 for v in plan["vlans"])
    assert len(plan["access_ports"]) == 1
    assert plan["access_ports"][0]["port"] == "GigabitEthernet0/1"
    assert plan["access_ports"][0]["vlan_id"] == 10
    assert plan["management"]["ip_address"] == "192.168.1.2"
    assert "write memory" in plan["commands"]


# ==============================================================================
# 4. Configuration Tracker Lifecycle Tests
# ==============================================================================

def test_10_configuration_tracker_lifecycle():
    tracker = PacketTracerConfigurationTracker()
    devices = [
        PTMPDeviceConfigPlan(
            untm_device_id="d1",
            pt_device_name="R1",
            hostname="R1",
            device_role="router",
            model_name="2911",
            status="pending",
        )
    ]
    status = tracker.init_config("proj1", devices)
    assert status.status == "configuring"
    assert status.total_devices == 1

    tracker.update_device_status("proj1", "d1", "success", output_logs=["OK"])
    finished = tracker.finish_config("proj1")
    assert finished.status == "completed"
    assert finished.configured_count == 1
    assert finished.failed_count == 0


def test_11_configuration_tracker_cancellation():
    tracker = PacketTracerConfigurationTracker()
    devices = [
        PTMPDeviceConfigPlan(
            untm_device_id="d1",
            pt_device_name="R1",
            hostname="R1",
            device_role="router",
            model_name="2911",
            status="pending",
        )
    ]
    tracker.init_config("proj2", devices)
    assert tracker.request_cancellation("proj2") is True
    assert tracker.is_cancelled("proj2") is True

    finished = tracker.finish_config("proj2")
    assert finished.status == "cancelled"


# ==============================================================================
# 5. Configuration Planner & Executor Unit Tests
# ==============================================================================

def test_12_configuration_planner_preview(db_session):
    mock_client = MagicMock()
    mock_client.is_ipc_ready = True
    planner = PacketTracerConfigurationPlanner(ipc_client=mock_client)

    # Use existing project
    proj = db_session.query(Project).filter(Project.id == "9aa31d87-45dd-4d73-95e4-544aad51d87e").first()
    if proj:
        preview = planner.plan_configuration(proj.id, db_session)
        assert preview.project_id == proj.id
        assert preview.total_devices == len(proj.topology_data.get("devices", []))
        assert preview.addressing_generated is True
        assert len(preview.devices) == 8


def test_13_configuration_executor_not_ipc_ready(db_session):
    mock_client = MagicMock()
    mock_client.is_ipc_ready = False
    executor = PacketTracerConfigurationExecutor(ipc_client=mock_client)

    req = PTMPConfigApplyRequest()
    with pytest.raises(Exception) as exc_info:
        executor.execute_configuration("9aa31d87-45dd-4d73-95e4-544aad51d87e", req, db_session)
    assert "not in IPC_READY state" in str(exc_info.value)


# ==============================================================================
# 6. API Endpoint Tests
# ==============================================================================

def test_14_api_config_preview_endpoint(test_client):
    res = test_client.post("/api/packet-tracer/projects/9aa31d87-45dd-4d73-95e4-544aad51d87e/configure/preview")
    assert res.status_code == 200
    data = res.json()
    assert data["project_id"] == "9aa31d87-45dd-4d73-95e4-544aad51d87e"
    assert data["total_devices"] == 8
    assert len(data["devices"]) == 8


def test_15_api_config_preview_nonexistent_project(test_client):
    res = test_client.post("/api/packet-tracer/projects/nonexistent-id/configure/preview")
    assert res.status_code == 404


def test_16_api_config_status_endpoint(test_client):
    res = test_client.get("/api/packet-tracer/projects/9aa31d87-45dd-4d73-95e4-544aad51d87e/configure/status")
    assert res.status_code == 200
    data = res.json()
    assert "status" in data


def test_17_api_config_cancel_endpoint(test_client):
    res = test_client.post("/api/packet-tracer/projects/9aa31d87-45dd-4d73-95e4-544aad51d87e/configure/cancel")
    assert res.status_code == 200
    data = res.json()
    assert "success" in data
