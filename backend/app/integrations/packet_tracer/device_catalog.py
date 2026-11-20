"""Verified Cisco Packet Tracer 9.0.0 device and connection catalog."""
from typing import List, Dict, Any, Optional
from app.schemas.untm import DeviceRole
from app.schemas.packet_tracer import DeviceModelMapping, PacketTracerCatalogResponse


# Verified Packet Tracer hardware definitions mapped from UNTM roles
PACKET_TRACER_DEVICE_CATALOG: List[DeviceModelMapping] = [
    DeviceModelMapping(
        untm_role=DeviceRole.ROUTER.value,
        pt_device_type="eRouter",
        pt_type_id=0,
        model_name="2911",
        default_interfaces=[
            "GigabitEthernet0/0",
            "GigabitEthernet0/1",
            "GigabitEthernet0/2",
        ],
        description="Cisco 2911 Integrated Services Router with 3 GigabitEthernet routed interfaces",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.ROUTER.value,
        pt_device_type="eRouter",
        pt_type_id=0,
        model_name="2901",
        default_interfaces=[
            "GigabitEthernet0/0",
            "GigabitEthernet0/1",
        ],
        description="Cisco 2901 Integrated Services Router with 2 GigabitEthernet routed interfaces",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.ROUTER.value,
        pt_device_type="eRouter",
        pt_type_id=0,
        model_name="1941",
        default_interfaces=[
            "GigabitEthernet0/0",
            "GigabitEthernet0/1",
        ],
        description="Cisco 1941 Modular Integrated Services Router",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.SWITCH_L2.value,
        pt_device_type="eSwitch",
        pt_type_id=1,
        model_name="2960-24TT",
        default_interfaces=[
            *[f"FastEthernet0/{i}" for i in range(1, 25)],
            "GigabitEthernet0/1",
            "GigabitEthernet0/2",
        ],
        description="Cisco Catalyst 2960-24TT Layer 2 Switch (24 FE + 2 GE uplink ports)",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.SWITCH_L3.value,
        pt_device_type="eMultiLayerSwitch",
        pt_type_id=16,
        model_name="3560-24PS",
        default_interfaces=[
            *[f"FastEthernet0/{i}" for i in range(1, 25)],
            "GigabitEthernet0/1",
            "GigabitEthernet0/2",
        ],
        description="Cisco Catalyst 3560-24PS Layer 3 Multi-Layer Switch with IP routing",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.SWITCH_L3.value,
        pt_device_type="eMultiLayerSwitch",
        pt_type_id=16,
        model_name="3650-24PS",
        default_interfaces=[
            *[f"GigabitEthernet1/0/{i}" for i in range(1, 25)],
            "GigabitEthernet1/1/1",
            "GigabitEthernet1/1/2",
            "GigabitEthernet1/1/3",
            "GigabitEthernet1/1/4",
        ],
        description="Cisco Catalyst 3650-24PS Layer 3 Switch with all Gigabit interfaces",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.FIREWALL.value,
        pt_device_type="eRouter",
        pt_type_id=0,
        model_name="5506-X",
        default_interfaces=[
            *[f"GigabitEthernet1/{i}" for i in range(1, 9)],
            "Management1/1",
        ],
        description="Cisco ASA 5506-X Adaptive Security Appliance Firewall",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.PC_HOST.value,
        pt_device_type="ePc",
        pt_type_id=8,
        model_name="PC-PT",
        default_interfaces=["FastEthernet0"],
        description="Generic Packet Tracer Workstation PC Host",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.SERVER.value,
        pt_device_type="eServer",
        pt_type_id=9,
        model_name="Server-PT",
        default_interfaces=["FastEthernet0", "GigabitEthernet0"],
        description="Generic Packet Tracer Enterprise Server with HTTP/DNS/DHCP services",
    ),
    DeviceModelMapping(
        untm_role=DeviceRole.CLOUD.value,
        pt_device_type="eCloud",
        pt_type_id=2,
        model_name="Cloud-PT",
        default_interfaces=["Ethernet6", "Serial0", "Serial1", "Modem4", "Modem5"],
        description="Packet Tracer WAN Emulation Cloud Hub",
    ),
]


# Verified cable types in Packet Tracer CONNECT_TYPES enum
PACKET_TRACER_CABLE_TYPES: List[Dict[str, Any]] = [
    {
        "id": "copper_straight",
        "name": "Copper Straight-Through",
        "pt_connect_type": 0,
        "recommended_for": ["host_to_switch", "switch_to_router"],
    },
    {
        "id": "copper_crossover",
        "name": "Copper Cross-Over",
        "pt_connect_type": 1,
        "recommended_for": ["switch_to_switch", "router_to_router", "host_to_host"],
    },
    {
        "id": "fiber",
        "name": "Fiber Optic",
        "pt_connect_type": 2,
        "recommended_for": ["high_speed_backbone"],
    },
    {
        "id": "serial_dte",
        "name": "Serial DTE / DCE",
        "pt_connect_type": 5,
        "recommended_for": ["router_wan_links"],
    },
    {
        "id": "console",
        "name": "Console Rollover",
        "pt_connect_type": 8,
        "recommended_for": ["out_of_band_management"],
    },
    {
        "id": "auto",
        "name": "Automatically Choose Connection Type",
        "pt_connect_type": -1,
        "recommended_for": ["general_interconnect"],
    },
]


class PacketTracerDeviceCatalog:
    """Provides device model lookups and UNTM-to-Packet-Tracer translations."""

    @classmethod
    def get_catalog_response(cls) -> PacketTracerCatalogResponse:
        """Return the complete verified catalog response."""
        return PacketTracerCatalogResponse(
            supported_devices=PACKET_TRACER_DEVICE_CATALOG,
            supported_cable_types=PACKET_TRACER_CABLE_TYPES,
            total_models=len(PACKET_TRACER_DEVICE_CATALOG),
        )

    @classmethod
    def get_default_model_for_role(cls, role: DeviceRole) -> Optional[DeviceModelMapping]:
        """Find the default recommended Packet Tracer model for a given UNTM role."""
        for mapping in PACKET_TRACER_DEVICE_CATALOG:
            if mapping.untm_role == role.value:
                return mapping
        return None
