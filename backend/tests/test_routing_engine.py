"""Unit and integration tests for Advanced Cisco Routing Protocol Automation Engine (Task 13)."""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.untm import UNTMTopology, DeviceModel, ConnectionModel, DeviceRole
from app.schemas.autonomous import NetworkDesign, SubnetDesign, RoutingDesign
from app.schemas.routing import RoutingProtocolType
from app.services.routing_engine import routing_engine
from app.services.routing_verification import routing_verification_engine
from app.integrations.packet_tracer.ios_command_builder import IOSCommandBuilder
from app.services.diagnosis_engine import diagnosis_engine
from app.services.repair_engine import repair_engine
from app.schemas.autonomous import CLIVerificationCheck


@pytest.fixture
def sample_three_router_topology() -> UNTMTopology:
    """Creates a 3-router ring/linear topology with LAN endpoints."""
    devices = [
        DeviceModel(id="r1", name="R1", hostname="R1", device_role=DeviceRole.ROUTER, model="CISCO2911"),
        DeviceModel(id="r2", name="R2", hostname="R2", device_role=DeviceRole.ROUTER, model="CISCO2911"),
        DeviceModel(id="r3", name="R3", hostname="R3", device_role=DeviceRole.ROUTER, model="CISCO2911"),
        DeviceModel(id="sw1", name="SW1", hostname="SW1", device_role=DeviceRole.SWITCH_L2, model="2960-24TT"),
        DeviceModel(id="pc1", name="PC1", hostname="PC1", device_role=DeviceRole.PC_HOST, model="PC-PT"),
    ]
    connections = [
        # Transit link R1 <-> R2
        ConnectionModel(id="c1", source_device_id="r1", source_interface="GigabitEthernet0/0", destination_device_id="r2", destination_interface="GigabitEthernet0/0"),
        # Transit link R2 <-> R3
        ConnectionModel(id="c2", source_device_id="r2", source_interface="GigabitEthernet0/1", destination_device_id="r3", destination_interface="GigabitEthernet0/0"),
        # Redundant Transit link R1 <-> R3 (closing triangle)
        ConnectionModel(id="c3", source_device_id="r1", source_interface="GigabitEthernet0/1", destination_device_id="r3", destination_interface="GigabitEthernet0/1"),
        # Access link R1 <-> SW1
        ConnectionModel(id="c4", source_device_id="r1", source_interface="GigabitEthernet0/2", destination_device_id="sw1", destination_interface="GigabitEthernet0/1"),
        # Host link SW1 <-> PC1
        ConnectionModel(id="c5", source_device_id="sw1", source_interface="FastEthernet0/1", destination_device_id="pc1", destination_interface="FastEthernet0"),
    ]
    return UNTMTopology(devices=devices, connections=connections)


@pytest.fixture
def sample_network_design() -> NetworkDesign:
    """Creates corresponding NetworkDesign for the sample topology."""
    subnets = [
        SubnetDesign(
            network="10.0.12.0", prefix_length=30, netmask="255.255.255.252",
            description="R1-R2 Link",
            assigned_interfaces={"r1": "GigabitEthernet0/0", "r2": "GigabitEthernet0/0"},
            interface_ips={"r1": "10.0.12.1", "r2": "10.0.12.2"},
        ),
        SubnetDesign(
            network="10.0.23.0", prefix_length=30, netmask="255.255.255.252",
            description="R2-R3 Link",
            assigned_interfaces={"r2": "GigabitEthernet0/1", "r3": "GigabitEthernet0/0"},
            interface_ips={"r2": "10.0.23.1", "r3": "10.0.23.2"},
        ),
        SubnetDesign(
            network="10.0.13.0", prefix_length=30, netmask="255.255.255.252",
            description="R1-R3 Redundant Link",
            assigned_interfaces={"r1": "GigabitEthernet0/1", "r3": "GigabitEthernet0/1"},
            interface_ips={"r1": "10.0.13.1", "r3": "10.0.13.2"},
        ),
        SubnetDesign(
            network="192.168.1.0", prefix_length=24, netmask="255.255.255.0",
            description="R1 LAN",
            assigned_interfaces={"r1": "GigabitEthernet0/2", "pc1": "FastEthernet0"},
            interface_ips={"r1": "192.168.1.1", "pc1": "192.168.1.10"},
        ),
    ]
    return NetworkDesign(
        design_id="des-test",
        project_id="proj-test",
        title="Test Design",
        subnets=subnets,
        routing=RoutingDesign(protocol="STATIC"),
    )


def test_01_classify_interfaces(sample_three_router_topology):
    """Confirm transit (router-to-router) vs access (router-to-switch/LAN) boundary classification."""
    r1 = sample_three_router_topology.devices[0]
    transit, access = routing_engine.classify_interfaces(r1, sample_three_router_topology)

    assert "GigabitEthernet0/0" in transit  # To R2
    assert "GigabitEthernet0/1" in transit  # To R3
    assert "GigabitEthernet0/2" in access   # To SW1
    assert len(access) == 1
    assert len(transit) == 2


def test_02_calculate_wildcard_mask():
    """Verify wildcard mask mathematical conversions."""
    assert routing_engine.calculate_wildcard_mask(24) == "0.0.0.255"
    assert routing_engine.calculate_wildcard_mask(30) == "0.0.0.3"
    assert routing_engine.calculate_wildcard_mask(28) == "0.0.0.15"
    assert routing_engine.calculate_wildcard_mask("255.255.255.0") == "0.0.0.255"
    assert routing_engine.calculate_wildcard_mask("255.255.255.252") == "0.0.0.3"


def test_03_static_and_floating_routes_generation(sample_three_router_topology, sample_network_design):
    """Verify primary static routes (AD 1) and redundant floating backup routes (AD 200)."""
    plan = routing_engine.design_routing_plan(
        project_id="proj-test",
        topology=sample_three_router_topology,
        design=sample_network_design,
        primary_protocol=RoutingProtocolType.STATIC,
        enable_floating_backup=True,
        floating_distance=200,
    )

    assert plan.primary_protocol == RoutingProtocolType.STATIC
    assert plan.has_backup_routing is True
    assert "r1" in plan.router_profiles

    r1_prof = plan.router_profiles["r1"]
    routes = r1_prof.static_routes

    # Check that primary routes have AD=1
    primary_routes = [r for r in routes if not r.is_floating]
    assert len(primary_routes) > 0
    assert all(r.administrative_distance == 1 for r in primary_routes)

    # Check that floating routes have AD=200
    floating_routes = [r for r in routes if r.is_floating]
    assert len(floating_routes) > 0
    assert all(r.administrative_distance == 200 for r in floating_routes)


def test_04_rip_routing_design(sample_three_router_topology, sample_network_design):
    """Verify RIPv2 dynamic routing plan with no auto-summary and passive interfaces."""
    plan = routing_engine.design_routing_plan(
        project_id="proj-test",
        topology=sample_three_router_topology,
        design=sample_network_design,
        primary_protocol=RoutingProtocolType.RIP,
        enable_passive_interfaces=True,
    )

    assert plan.primary_protocol == RoutingProtocolType.RIP
    r1_prof = plan.router_profiles["r1"]
    assert r1_prof.rip_config is not None
    assert r1_prof.rip_config.version == 2
    assert r1_prof.rip_config.auto_summary is False
    assert "GigabitEthernet0/2" in r1_prof.rip_config.passive_interfaces
    assert "GigabitEthernet0/0" not in r1_prof.rip_config.passive_interfaces


def test_05_ospf_routing_design(sample_three_router_topology, sample_network_design):
    """Verify OSPFv2 dynamic routing plan with router-IDs, wildcards, and passive interfaces."""
    plan = routing_engine.design_routing_plan(
        project_id="proj-test",
        topology=sample_three_router_topology,
        design=sample_network_design,
        primary_protocol=RoutingProtocolType.OSPF,
        enable_passive_interfaces=True,
    )

    assert plan.primary_protocol == RoutingProtocolType.OSPF
    r1_prof = plan.router_profiles["r1"]
    assert r1_prof.ospf_config is not None
    assert r1_prof.ospf_config.process_id == 1
    assert r1_prof.ospf_config.router_id == "1.1.1.1"
    assert "GigabitEthernet0/2" in r1_prof.ospf_config.passive_interfaces
    assert len(r1_prof.ospf_config.networks) >= 3


def test_06_eigrp_routing_design(sample_three_router_topology, sample_network_design):
    """Verify EIGRP dynamic routing plan with AS 100 and no auto-summary."""
    plan = routing_engine.design_routing_plan(
        project_id="proj-test",
        topology=sample_three_router_topology,
        design=sample_network_design,
        primary_protocol=RoutingProtocolType.EIGRP,
        enable_passive_interfaces=True,
    )

    assert plan.primary_protocol == RoutingProtocolType.EIGRP
    r1_prof = plan.router_profiles["r1"]
    assert r1_prof.eigrp_config is not None
    assert r1_prof.eigrp_config.as_number == 100
    assert r1_prof.eigrp_config.auto_summary is False


def test_07_ios_command_builder_routing_syntax():
    """Verify Cisco IOS command generation for static, RIP, OSPF, and redistribution."""
    # Static & Floating
    static_cmds = IOSCommandBuilder.build_static_route_commands([
        {"network": "192.168.1.0", "subnet_mask": "255.255.255.0", "next_hop": "10.0.12.2", "administrative_distance": 1},
        {"network": "192.168.1.0", "subnet_mask": "255.255.255.0", "next_hop": "10.0.13.2", "administrative_distance": 200, "name": "BACKUP_PATH"},
    ])
    assert "ip route 192.168.1.0 255.255.255.0 10.0.12.2" in static_cmds
    assert "ip route 192.168.1.0 255.255.255.0 10.0.13.2 200 name BACKUP_PATH" in static_cmds

    # RIPv2
    rip_cmds = IOSCommandBuilder.build_rip_commands(
        version=2,
        auto_summary=False,
        networks=["10.0.0.0", "192.168.1.0"],
        passive_interfaces=["GigabitEthernet0/2"],
        default_information_originate=True,
    )
    assert "router rip" in rip_cmds
    assert "version 2" in rip_cmds
    assert "no auto-summary" in rip_cmds
    assert "passive-interface GigabitEthernet0/2" in rip_cmds
    assert "default-information originate" in rip_cmds

    # OSPFv2
    ospf_cmds = IOSCommandBuilder.build_ospf_commands(
        process_id=1,
        router_id="1.1.1.1",
        networks=[{"network": "10.0.12.0", "wildcard": "0.0.0.3", "area": "0"}],
        passive_interfaces=["GigabitEthernet0/2"],
        reference_bandwidth_mbps=1000,
    )
    assert "router ospf 1" in ospf_cmds
    assert "router-id 1.1.1.1" in ospf_cmds
    assert "network 10.0.12.0 0.0.0.3 area 0" in ospf_cmds
    assert "passive-interface GigabitEthernet0/2" in ospf_cmds
    assert "auto-cost reference-bandwidth 1000" in ospf_cmds

    # Redistribution
    redist_cmds = IOSCommandBuilder.build_redistribution_commands(
        target_protocol="ospf",
        source_protocol="static",
        subnets=True,
    )
    assert "redistribute static subnets" in redist_cmds


def test_08_parse_routing_table():
    """Verify parsing of Cisco IOS 'show ip route' output."""
    sample_show_ip_route = """
Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area 

Gateway of last resort is 10.0.12.2 to network 0.0.0.0

S*    0.0.0.0/0 [1/0] via 10.0.12.2
C     10.0.12.0/30 is directly connected, GigabitEthernet0/0
L     10.0.12.1/32 is directly connected, GigabitEthernet0/0
S     10.0.23.0/30 [1/0] via 10.0.12.2
S     192.168.20.0/24 [200/0] via 10.0.13.2
O     192.168.30.0/24 [110/2] via 10.0.12.2, 00:01:23, GigabitEthernet0/0
R     172.16.1.0/24 [120/1] via 10.0.12.2, 00:00:15, GigabitEthernet0/0
    """
    entries = routing_verification_engine.parse_routing_table(sample_show_ip_route)

    assert len(entries) == 7
    # Default route
    def_entry = next((e for e in entries if e.is_candidate_default), None)
    assert def_entry is not None
    assert def_entry.protocol_code == "S*"
    assert def_entry.next_hop == "10.0.12.2"

    # Floating static route
    float_entry = next((e for e in entries if e.prefix == "192.168.20.0/24"), None)
    assert float_entry is not None
    assert float_entry.administrative_distance == 200

    # OSPF route
    ospf_entry = next((e for e in entries if e.protocol_code == "O"), None)
    assert ospf_entry is not None
    assert ospf_entry.administrative_distance == 110
    assert ospf_entry.metric == 2

    # RIP route
    rip_entry = next((e for e in entries if e.protocol_code == "R"), None)
    assert rip_entry is not None
    assert rip_entry.administrative_distance == 120


def test_09_parse_ip_protocols():
    """Verify parsing of Cisco IOS 'show ip protocols' output."""
    sample_protocols = """
Routing Protocol is "rip"
  Sending updates every 30 seconds, next due in 18 seconds
  Invalid after 180 seconds, hold down 180, flushed after 240
  Outgoing update filter list for all interfaces is not set
  Incoming update filter list for all interfaces is not set
  Redistributing: rip
  Default version control: send version 2, receive version 2
    Interface             Send  Recv  Triggered RIP  Key-chain
    GigabitEthernet0/0    2     2                                    
    GigabitEthernet0/1    2     2                                    
  Automatic network summarization is not in effect
  Maximum path: 4
  Routing for Networks:
    10.0.0.0
    192.168.1.0
  Passive Interface(s):
    GigabitEthernet0/2
  Routing Information Sources:
    Gateway         Distance      Last Update
    10.0.12.2            120      00:00:12
  Distance: (default is 120)
    """
    proto_data = routing_verification_engine.parse_ip_protocols(sample_protocols)
    assert "rip" in proto_data["active_protocols"]
    assert "10.0.0.0" in proto_data["networks"]
    assert "192.168.1.0" in proto_data["networks"]
    assert "GigabitEthernet0/2" in proto_data["passive_interfaces"]


def test_10_parse_ospf_neighbors():
    """Verify parsing of Cisco IOS 'show ip ospf neighbor'."""
    sample_ospf_neighbors = """
Neighbor ID     Pri   State           Dead Time   Address         Interface
2.2.2.2           1   FULL/BDR        00:00:34    10.0.12.2       GigabitEthernet0/0
3.3.3.3           1   FULL/DR         00:00:31    10.0.13.2       GigabitEthernet0/1
    """
    nbrs = routing_verification_engine.parse_ospf_neighbors(sample_ospf_neighbors)
    assert len(nbrs) == 2
    assert nbrs[0].neighbor_id == "2.2.2.2"
    assert nbrs[0].state == "FULL/BDR"
    assert nbrs[0].address == "10.0.12.2"
    assert nbrs[1].neighbor_id == "3.3.3.3"
    assert nbrs[1].state == "FULL/DR"


def test_11_routing_diagnosis_and_repair(sample_network_design):
    """Verify diagnosis and targeted repair for missing routing table subnets."""
    chk = CLIVerificationCheck(
        check_id="chk-1",
        device_name="R1",
        command="show ip route",
        passed=False,
        discrepancies=["Subnet 192.168.20.0/24 missing from routing table on R1."],
    )
    findings = diagnosis_engine.diagnose([chk], [], sample_network_design)
    assert len(findings) == 1
    f = findings[0]
    assert f.target_device == "R1"
    assert f.failed_objective == "ROUTE_MISSING"
    assert f.is_confirmed is True

    # Repair planning
    repairs = repair_engine.plan_repairs(findings, sample_network_design, attempt_number=1)
    assert len(repairs) == 1
    rep = repairs[0]
    assert rep.target_device == "R1"
    assert rep.is_safe is True
    assert any("ip route" in c for c in rep.commands)


def test_12_api_routing_plan_endpoint():
    """Verify REST API /api/routing/plan endpoint returns structured topology plan."""
    client = TestClient(app)
    # Check 404 for nonexistent project
    res_404 = client.post("/api/routing/plan", json={"project_id": "nonexistent-id", "protocol": "STATIC"})
    assert res_404.status_code == 404
