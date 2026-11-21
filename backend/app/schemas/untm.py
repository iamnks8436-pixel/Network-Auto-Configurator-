"""Universal Network Topology Model (UNTM) - Specification v1.1.0.

This vendor-agnostic specification models network devices, physical and logical
interfaces, interconnects, addressing plans, and visual topologies for Network
Auto-Configurator (NAC).
"""
from datetime import datetime, timezone
from enum import Enum
import ipaddress
import re
from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DeviceRole(str, Enum):
    """Standardized network device roles."""
    ROUTER = "router"
    SWITCH_L2 = "switch_l2"
    SWITCH_L3 = "switch_l3"
    FIREWALL = "firewall"
    PC_HOST = "pc_host"
    SERVER = "server"
    CLOUD = "cloud"
    UNKNOWN = "unknown"
    # Legacy compatibility aliases
    SWITCH = "switch"
    HOST = "host"
    ACCESS_POINT = "access_point"


# Backwards compatible alias
DeviceType = DeviceRole


class LinkType(str, Enum):
    """Standard link media and protocol types."""
    ETHERNET = "ethernet"
    FAST_ETHERNET = "fast_ethernet"
    GIGABIT_ETHERNET = "gigabit_ethernet"
    TEN_GIGABIT_ETHERNET = "ten_gigabit_ethernet"
    SERIAL = "serial"
    FIBER = "fiber"
    WIRELESS = "wireless"
    LOOPBACK = "loopback"
    VIRTUAL = "virtual"
    UNKNOWN = "unknown"


class InterfaceType(str, Enum):
    PHYSICAL = "physical"
    LOOPBACK = "loopback"
    VLAN = "vlan"
    PORT_CHANNEL = "port_channel"
    SUBINTERFACE = "subinterface"
    MANAGEMENT = "management"
    TUNNEL = "tunnel"
    UNKNOWN = "unknown"


def is_valid_ipv4(ip: str) -> bool:
    """Helper to check if a string is a valid IPv4 address."""
    try:
        ipaddress.IPv4Address(ip.strip())
        return True
    except (ValueError, AttributeError):
        return False


def is_valid_ipv6(ip: str) -> bool:
    """Helper to check if a string is a valid IPv6 address."""
    try:
        ipaddress.IPv6Address(ip.strip())
        return True
    except (ValueError, AttributeError):
        return False


def is_valid_mac(mac: str) -> bool:
    """Validate standard MAC address formats: XX:XX:XX:XX:XX:XX, XX-XX-XX-XX-XX-XX, or XXXX.XXXX.XXXX."""
    pattern = re.compile(
        r"^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$|^([0-9A-Fa-f]{4}\.){2}([0-9A-Fa-f]{4})$"
    )
    return bool(pattern.match(mac.strip()))


class InterfaceModel(BaseModel):
    """Interface model representing a physical, logical, or virtual device port."""
    id: str = Field(description="Unique interface identifier within the device, e.g. 'Gi0/0'")
    name: str = Field(description="Human-readable interface name, e.g. 'GigabitEthernet0/0'")
    interface_type: Optional[Union[InterfaceType, str]] = Field(default=None, description="Interface category")
    
    # Addressing
    ipv4_address: Optional[str] = Field(default=None, description="IPv4 host address without CIDR")
    ipv4_prefix_len: Optional[int] = Field(default=None, description="IPv4 CIDR prefix length (0-32)")
    ipv6_address: Optional[str] = Field(default=None, description="IPv6 address with or without prefix")
    mac_address: Optional[str] = Field(default=None, description="Hardware MAC address")

    # State & L2/L3 Parameters
    admin_state: Optional[str] = Field(default="up", description="Administrative state ('up', 'down')")
    operational_state: Optional[str] = Field(default="unknown", description="Operational state ('up', 'down', 'unknown')")
    vlan_id: Optional[int] = Field(default=None, description="VLAN number (1-4094)")
    description: Optional[str] = Field(default=None, description="Interface description/label")
    speed: Optional[str] = Field(default=None, description="Interface speed (e.g. '1G', '10G', 'auto')")
    duplex: Optional[str] = Field(default=None, description="Duplex mode (e.g. 'full', 'half', 'auto')")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Vendor or platform specific attributes")

    # Legacy fields for backward compatibility
    ip_address: Optional[str] = None
    subnet_mask: Optional[str] = None
    enabled: Optional[bool] = None
    vlan: Optional[int] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_interface_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        # Normalize legacy 'ip_address' (e.g. '192.168.1.1/24' or '192.168.1.1')
        if "ip_address" in data and data["ip_address"] and not data.get("ipv4_address"):
            raw_ip = str(data["ip_address"]).strip()
            if "/" in raw_ip:
                parts = raw_ip.split("/", 1)
                data["ipv4_address"] = parts[0]
                if not data.get("ipv4_prefix_len"):
                    try:
                        data["ipv4_prefix_len"] = int(parts[1])
                    except ValueError:
                        pass
            else:
                data["ipv4_address"] = raw_ip

        # Synchronize ipv4_address back to ip_address for legacy callers
        if data.get("ipv4_address") and not data.get("ip_address"):
            prefix = f"/{data['ipv4_prefix_len']}" if data.get("ipv4_prefix_len") is not None else ""
            data["ip_address"] = f"{data['ipv4_address']}{prefix}"

        # Normalize legacy 'subnet_mask'
        if data.get("subnet_mask") and not data.get("ipv4_prefix_len"):
            sm = str(data["subnet_mask"]).strip()
            if sm.isdigit():
                data["ipv4_prefix_len"] = int(sm)
            elif sm.startswith("/"):
                try:
                    data["ipv4_prefix_len"] = int(sm[1:])
                except ValueError:
                    pass

        # Normalize legacy 'enabled'
        if "enabled" in data and data["enabled"] is not None and not data.get("admin_state"):
            data["admin_state"] = "up" if data["enabled"] else "down"
        if data.get("admin_state") and "enabled" not in data:
            data["enabled"] = (str(data["admin_state"]).lower() == "up")

        # Normalize legacy 'vlan'
        if data.get("vlan") is not None and data.get("vlan_id") is None:
            data["vlan_id"] = data["vlan"]
        if data.get("vlan_id") is not None and data.get("vlan") is None:
            data["vlan"] = data["vlan_id"]

        return data


class DevicePosition(BaseModel):
    """Visual canvas 2D coordinates."""
    x: float = Field(default=0.0, description="X coordinate on canvas")
    y: float = Field(default=0.0, description="Y coordinate on canvas")


class DeviceModel(BaseModel):
    """Network device specification."""
    id: str = Field(description="Unique device identifier (e.g. 'R1', 'SW1')")
    hostname: str = Field(description="Hostname or device label")
    device_role: DeviceRole = Field(default=DeviceRole.ROUTER, description="Standardized device role")
    vendor: Optional[str] = Field(default=None, description="Hardware vendor (e.g. 'Cisco', 'Juniper')")
    model: Optional[str] = Field(default=None, description="Hardware model (e.g. '2911', 'vIOS')")
    platform: Optional[str] = Field(default=None, description="OS platform (e.g. 'cisco_ios', 'cisco_xe')")
    management_ip: Optional[str] = Field(default=None, description="Dedicated management interface IP")
    position: DevicePosition = Field(default_factory=DevicePosition)
    interfaces: List[InterfaceModel] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Platform or custom properties")
    detection_source: Optional[str] = Field(default="manual", description="Source: 'manual', 'pnetlab', 'packet_tracer', 'vision'")
    confidence_score: Optional[float] = Field(default=None, description="Detection confidence (0.0 to 1.0)")

    # Legacy compatibility fields
    name: Optional[str] = None
    device_type: Optional[DeviceRole] = None
    custom_properties: Optional[Dict[str, Any]] = None

    @property
    def type(self) -> str:
        """Normalized device type string ('router', 'switch', 'pc', 'server')."""
        role = self.device_role.value if hasattr(self.device_role, "value") else str(self.device_role or "")
        role = role.lower()
        if "router" in role:
            return "router"
        if "switch" in role:
            return "switch"
        if "pc" in role or "host" in role:
            return "pc"
        if "server" in role:
            return "server"
        return role

    @model_validator(mode="before")
    @classmethod
    def normalize_device_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        # Normalize hostname / name
        if "name" in data and not data.get("hostname"):
            data["hostname"] = data["name"]
        elif "hostname" in data and not data.get("name"):
            data["name"] = data["hostname"]

        # Normalize device_role / device_type
        role_val = data.get("device_role") or data.get("device_type")
        if role_val:
            role_str = str(role_val).lower()
            if role_str == "switch":
                role_val = DeviceRole.SWITCH_L2
            elif role_str == "host":
                role_val = DeviceRole.PC_HOST
            data["device_role"] = role_val
            data["device_type"] = role_val

        # Normalize metadata / custom_properties
        meta = data.get("metadata") or data.get("custom_properties") or {}
        data["metadata"] = meta
        data["custom_properties"] = meta

        return data


class ConnectionModel(BaseModel):
    """Network connection between two devices and interfaces."""
    id: str = Field(description="Unique link identifier")
    source_device_id: str = Field(description="Source device identifier")
    source_interface: Optional[str] = Field(default=None, description="Source interface name or ID")
    destination_device_id: str = Field(description="Destination / target device identifier")
    destination_interface: Optional[str] = Field(default=None, description="Destination interface name or ID")
    link_type: LinkType = Field(default=LinkType.GIGABIT_ETHERNET)
    link_speed: Optional[str] = Field(default=None, description="Link bandwidth/speed")
    network_segment: Optional[str] = Field(default=None, description="Subnet or network CIDR segment")
    detection_source: Optional[str] = Field(default="manual")
    confidence_score: Optional[float] = Field(default=None)
    is_unresolved: bool = Field(default=False, description="True if one or both interface endpoints are unknown/unresolved")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Platform or custom connection attributes")

    # Legacy fields
    target_device_id: Optional[str] = None
    target_interface: Optional[str] = None
    subnet: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_connection_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        # Normalize destination_device_id / target_device_id
        if "target_device_id" in data and not data.get("destination_device_id"):
            data["destination_device_id"] = data["target_device_id"]
        elif "destination_device_id" in data and not data.get("target_device_id"):
            data["target_device_id"] = data["destination_device_id"]

        # Normalize destination_interface / target_interface
        if "target_interface" in data and not data.get("destination_interface"):
            data["destination_interface"] = data["target_interface"]
        elif "destination_interface" in data and not data.get("target_interface"):
            data["target_interface"] = data["destination_interface"]

        # Normalize network_segment / subnet
        if "subnet" in data and not data.get("network_segment"):
            data["network_segment"] = data["subnet"]
        elif "network_segment" in data and not data.get("subnet"):
            data["subnet"] = data["network_segment"]

        # Mark unresolved if either endpoint interface is missing
        if not data.get("source_interface") or not data.get("destination_interface"):
            data["is_unresolved"] = True

        return data


class UNTMTopology(BaseModel):
    """Universal Network Topology Model root representation."""
    id: Optional[str] = None
    name: str = Field(default="Untitled Topology")
    description: Optional[str] = None
    schema_version: str = Field(default="1.1.0", description="UNTM specification schema version")
    source_platform: Optional[str] = Field(default="manual", description="Origin: 'manual', 'pnetlab', 'packet_tracer', 'vision'")
    created_at: Optional[datetime] = Field(default_factory=utc_now)
    updated_at: Optional[datetime] = Field(default_factory=utc_now)
    devices: List[DeviceModel] = Field(default_factory=list)
    connections: List[ConnectionModel] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    # Legacy field
    version: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_topology_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        if "version" in data and not data.get("schema_version"):
            data["schema_version"] = data["version"]
        elif "schema_version" in data and not data.get("version"):
            data["version"] = data["schema_version"]

        return data
