"""Tests for Task 03 — Universal Network Topology Model (UNTM) Enhancement & Validation."""
import json
import pytest
from app.schemas.untm import (
    UNTMTopology,
    DeviceModel,
    DeviceRole,
    InterfaceModel,
    InterfaceType,
    ConnectionModel,
    LinkType,
)
from app.topology.validator import validate_topology, ValidationSeverity


def test_1_valid_topology():
    """1. Test that a well-formed topology passes validation with zero errors."""
    topo = UNTMTopology(
        name="Branch-Valid",
        devices=[
            DeviceModel(
                id="R1",
                hostname="Core-R1",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="GigabitEthernet0/0", ipv4_address="10.0.0.1", ipv4_prefix_len=30)
                ]
            ),
            DeviceModel(
                id="R2",
                hostname="Branch-R2",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="GigabitEthernet0/0", ipv4_address="10.0.0.2", ipv4_prefix_len=30)
                ]
            )
        ],
        connections=[
            ConnectionModel(
                id="c1",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="R2",
                destination_interface="Gi0/0",
                network_segment="10.0.0.0/30"
            )
        ]
    )

    result = validate_topology(topo)
    assert result.is_valid is True
    assert result.total_errors == 0


def test_2_multiple_device_types():
    """2. Test supporting all standard device roles."""
    roles = [
        DeviceRole.ROUTER,
        DeviceRole.SWITCH_L2,
        DeviceRole.SWITCH_L3,
        DeviceRole.FIREWALL,
        DeviceRole.PC_HOST,
        DeviceRole.SERVER,
        DeviceRole.CLOUD,
        DeviceRole.UNKNOWN,
    ]

    devices = [
        DeviceModel(id=f"D_{idx}", hostname=f"Host-{idx}", device_role=role)
        for idx, role in enumerate(roles)
    ]
    topo = UNTMTopology(name="Multi-Role-Lab", devices=devices)
    assert len(topo.devices) == 8
    for d, expected_role in zip(topo.devices, roles):
        assert d.device_role == expected_role


def test_3_multiple_interfaces():
    """3. Test supporting multiple interface types and addressing configurations."""
    dev = DeviceModel(
        id="SW1",
        hostname="Distribution-SW1",
        device_role=DeviceRole.SWITCH_L3,
        interfaces=[
            InterfaceModel(id="Gi0/1", name="GigabitEthernet0/1", interface_type=InterfaceType.PHYSICAL, speed="1G"),
            InterfaceModel(id="Lo0", name="Loopback0", interface_type=InterfaceType.LOOPBACK, ipv4_address="1.1.1.1", ipv4_prefix_len=32),
            InterfaceModel(id="Vlan10", name="Vlan10", interface_type=InterfaceType.VLAN, vlan_id=10, ipv4_address="192.168.10.1", ipv4_prefix_len=24),
            InterfaceModel(id="Po1", name="Port-channel1", interface_type=InterfaceType.PORT_CHANNEL, description="LACP Uplink"),
        ]
    )
    assert len(dev.interfaces) == 4
    assert dev.interfaces[2].vlan_id == 10
    assert dev.interfaces[1].ipv4_address == "1.1.1.1"


def test_4_valid_connections():
    """4. Test valid connections linking properly defined devices and interfaces."""
    topo = UNTMTopology(
        name="Connected-Pair",
        devices=[
            DeviceModel(id="R1", hostname="R1", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
            DeviceModel(id="SW1", hostname="SW1", interfaces=[InterfaceModel(id="Fa0/1", name="Fa0/1")]),
        ],
        connections=[
            ConnectionModel(
                id="link-1",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="SW1",
                destination_interface="Fa0/1",
                link_type=LinkType.GIGABIT_ETHERNET
            )
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is True
    assert result.total_errors == 0


def test_5_invalid_ip_addresses():
    """5. Test that malformed IPv4 addresses are flagged as validation errors."""
    topo = UNTMTopology(
        name="Bad-IP-Lab",
        devices=[
            DeviceModel(
                id="R1",
                hostname="R1",
                interfaces=[
                    InterfaceModel(id="eth0", name="eth0", ipv4_address="999.300.1.1"),
                    InterfaceModel(id="eth1", name="eth1", ipv4_address="not-an-ip"),
                ]
            )
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is False
    assert result.total_errors >= 2
    ip_issues = [i for i in result.issues if i.code == "INVALID_IPV4"]
    assert len(ip_issues) == 2


def test_6_invalid_prefix_lengths():
    """6. Test that invalid prefix lengths (<0 or >32) are flagged as errors."""
    topo = UNTMTopology(
        name="Bad-Prefix-Lab",
        devices=[
            DeviceModel(
                id="R1",
                hostname="R1",
                interfaces=[
                    InterfaceModel(id="eth0", name="eth0", ipv4_address="10.0.0.1", ipv4_prefix_len=35),
                    InterfaceModel(id="eth1", name="eth1", ipv4_address="10.0.0.2", ipv4_prefix_len=-1),
                ]
            )
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is False
    prefix_issues = [i for i in result.issues if i.code == "INVALID_PREFIX_LENGTH"]
    assert len(prefix_issues) == 2


def test_7_duplicate_ip_addresses():
    """7. Test detection of duplicate IP addresses across active interfaces on different devices."""
    topo = UNTMTopology(
        name="Duplicate-IP-Lab",
        devices=[
            DeviceModel(
                id="R1",
                hostname="R1",
                interfaces=[InterfaceModel(id="eth0", name="eth0", ipv4_address="192.168.1.1", admin_state="up")]
            ),
            DeviceModel(
                id="R2",
                hostname="R2",
                interfaces=[InterfaceModel(id="eth0", name="eth0", ipv4_address="192.168.1.1", admin_state="up")]
            ),
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is False
    dup_ip_issues = [i for i in result.issues if i.code == "DUPLICATE_IP"]
    assert len(dup_ip_issues) >= 1
    assert "192.168.1.1" in dup_ip_issues[0].message


def test_8_duplicate_hostnames():
    """8. Test detection of duplicate hostnames across devices (generates warning)."""
    topo = UNTMTopology(
        name="Duplicate-Hostname-Lab",
        devices=[
            DeviceModel(id="R1", hostname="CoreRouter", interfaces=[InterfaceModel(id="eth0", name="eth0")]),
            DeviceModel(id="R2", hostname="CoreRouter", interfaces=[InterfaceModel(id="eth0", name="eth0")]),
        ],
        connections=[
            ConnectionModel(id="c1", source_device_id="R1", source_interface="eth0", destination_device_id="R2", destination_interface="eth0")
        ]
    )
    result = validate_topology(topo)
    # Hostname duplication is a warning, not a structural hard error
    dup_issues = [i for i in result.issues if i.code == "DUPLICATE_HOSTNAME"]
    assert len(dup_issues) == 1
    assert dup_issues[0].severity == ValidationSeverity.WARNING
    assert result.is_valid is True  # Structural validity preserved


def test_9_missing_devices_in_connections():
    """9. Test connection referencing nonexistent source or destination device ID."""
    topo = UNTMTopology(
        name="Missing-Device-Lab",
        devices=[
            DeviceModel(id="R1", hostname="R1", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")])
        ],
        connections=[
            ConnectionModel(
                id="bad-link",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="GHOST_ROUTER",
                destination_interface="Gi0/0"
            )
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is False
    missing_dev_issues = [i for i in result.issues if i.code == "CONNECTION_NONEXISTENT_DEVICE"]
    assert len(missing_dev_issues) == 1
    assert "GHOST_ROUTER" in missing_dev_issues[0].message


def test_10_missing_interfaces():
    """10. Test connection referencing a nonexistent interface on an existing device."""
    topo = UNTMTopology(
        name="Missing-Interface-Lab",
        devices=[
            DeviceModel(id="R1", hostname="R1", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
            DeviceModel(id="R2", hostname="R2", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
        ],
        connections=[
            ConnectionModel(
                id="c1",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="R2",
                destination_interface="TenGigabitEthernet99/99"  # Does not exist on R2
            )
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is False
    missing_intf_issues = [i for i in result.issues if i.code == "CONNECTION_NONEXISTENT_INTERFACE"]
    assert len(missing_intf_issues) == 1
    assert "TenGigabitEthernet99/99" in missing_intf_issues[0].message


def test_11_self_connections():
    """11. Test detection of self-connected loops (source_device == dest_device)."""
    topo = UNTMTopology(
        name="Self-Loop-Lab",
        devices=[
            DeviceModel(
                id="R1",
                hostname="R1",
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0"),
                    InterfaceModel(id="Gi0/1", name="Gi0/1"),
                ]
            )
        ],
        connections=[
            ConnectionModel(
                id="self-c1",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="R1",
                destination_interface="Gi0/1"
            )
        ]
    )
    result = validate_topology(topo)
    assert result.is_valid is False
    self_issues = [i for i in result.issues if i.code == "SELF_CONNECTION"]
    assert len(self_issues) == 1


def test_12_disconnected_devices():
    """12. Test NetworkX graph analysis detecting isolated/disconnected devices in multi-node topologies."""
    topo = UNTMTopology(
        name="Disconnected-Lab",
        devices=[
            DeviceModel(id="R1", hostname="R1", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
            DeviceModel(id="R2", hostname="R2", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
            DeviceModel(id="ISOLATED_DEV", hostname="Lonely-Host", interfaces=[]),
        ],
        connections=[
            ConnectionModel(id="c1", source_device_id="R1", source_interface="Gi0/0", destination_device_id="R2", destination_interface="Gi0/0")
        ]
    )
    result = validate_topology(topo)
    # Disconnected device is a warning per requirements: "Warnings must not automatically invalidate"
    disc_issues = [i for i in result.issues if i.code == "DISCONNECTED_DEVICE"]
    assert len(disc_issues) == 1
    assert disc_issues[0].related_device_ids == ["ISOLATED_DEV"]
    assert result.is_valid is True  # No errors, only warning


def test_13_unresolved_interfaces():
    """13. Test connections where interface endpoints are unknown/unresolved."""
    topo = UNTMTopology(
        name="Unresolved-Lab",
        devices=[
            DeviceModel(id="R1", hostname="R1", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
            DeviceModel(id="R2", hostname="R2", interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0")]),
        ],
        connections=[
            ConnectionModel(
                id="partial-link",
                source_device_id="R1",
                source_interface="Gi0/0",
                destination_device_id="R2",
                destination_interface=None,  # Unknown destination interface
                is_unresolved=True
            )
        ]
    )
    result = validate_topology(topo)
    unresolved_issues = [i for i in result.issues if i.code == "UNRESOLVED_INTERFACE"]
    assert len(unresolved_issues) >= 1
    assert unresolved_issues[0].severity == ValidationSeverity.WARNING


def test_14_json_serialization_and_deserialization():
    """14. Test full serialization to JSON and round-trip deserialization back to UNTM model."""
    original = UNTMTopology(
        name="Serialization-Test",
        description="Testing JSON round-trip stability",
        schema_version="1.1.0",
        source_platform="pnetlab",
        devices=[
            DeviceModel(
                id="FW1",
                hostname="ASA-Edge",
                device_role=DeviceRole.FIREWALL,
                vendor="Cisco",
                model="ASAv",
                management_ip="192.168.100.1",
                interfaces=[
                    InterfaceModel(
                        id="m0/0",
                        name="Management0/0",
                        interface_type=InterfaceType.MANAGEMENT,
                        ipv4_address="192.168.100.1",
                        ipv4_prefix_len=24,
                        admin_state="up",
                    )
                ],
                metadata={"zone": "outside", "cluster_id": 1}
            )
        ],
        connections=[],
        metadata={"lab_id": "lab-42"}
    )

    json_str = original.model_dump_json(indent=2)
    deserialized = UNTMTopology.model_validate_json(json_str)

    assert deserialized.name == original.name
    assert deserialized.schema_version == "1.1.0"
    assert len(deserialized.devices) == 1
    dev = deserialized.devices[0]
    assert dev.device_role == DeviceRole.FIREWALL
    assert dev.management_ip == "192.168.100.1"
    assert dev.interfaces[0].ipv4_address == "192.168.100.1"
    assert dev.metadata["zone"] == "outside"


def test_15_existing_project_compatibility():
    """15. Test backwards compatibility: ensure legacy Task 01 dictionary schema can be parsed without errors."""
    legacy_project_dict = {
        "version": "1.0.0",
        "name": "Legacy Branch Lab",
        "devices": [
            {
                "id": "R1",
                "name": "Core-R1",
                "device_type": "router",
                "model": "Cisco 2911",
                "position": {"x": 150.0, "y": 180.0},
                "interfaces": [
                    {
                        "id": "eth0",
                        "name": "GigabitEthernet0/0",
                        "ip_address": "192.168.1.1/24",
                        "enabled": True
                    }
                ],
                "custom_properties": {"legacy_tag": "task01"}
            },
            {
                "id": "SW1",
                "name": "SW1-Core",
                "device_type": "switch",
                "position": {"x": 420.0, "y": 180.0},
                "interfaces": [
                    {
                        "id": "Fa0/1",
                        "name": "FastEthernet0/1",
                        "enabled": True
                    }
                ]
            }
        ],
        "connections": [
            {
                "id": "e-r1-sw1",
                "source_device_id": "R1",
                "source_interface": "eth0",
                "target_device_id": "SW1",
                "target_interface": "Fa0/1",
                "subnet": "192.168.1.0/24"
            }
        ]
    }

    # Deserializing legacy format must succeed and normalize fields
    model = UNTMTopology.model_validate(legacy_project_dict)
    assert model.name == "Legacy Branch Lab"
    assert len(model.devices) == 2
    r1 = model.devices[0]
    assert r1.hostname == "Core-R1"
    assert r1.name == "Core-R1"
    assert r1.device_role == DeviceRole.ROUTER
    assert r1.metadata == {"legacy_tag": "task01"}
    assert r1.interfaces[0].ipv4_address == "192.168.1.1"
    assert r1.interfaces[0].ipv4_prefix_len == 24
    assert r1.interfaces[0].admin_state == "up"

    sw1 = model.devices[1]
    assert sw1.device_role == DeviceRole.SWITCH_L2  # Normalized from "switch"

    conn = model.connections[0]
    assert conn.destination_device_id == "SW1"
    assert conn.network_segment == "192.168.1.0/24"

    # Validation must run on legacy format cleanly
    result = validate_topology(model)
    assert result.is_valid is True
    assert result.total_errors == 0

