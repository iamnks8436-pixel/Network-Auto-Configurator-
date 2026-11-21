"""Pydantic schemas for Cisco Routing Protocol Automation Engine.

Defines typed configurations, parameters, and verification structures for:
- Static, Default, and Floating Static Routing
- RIPv2 Classless Routing
- OSPFv2 Single- and Multi-Area Routing
- EIGRP Classic Routing
- Cross-Protocol Route Redistribution
"""
from __future__ import annotations
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any
from pydantic import BaseModel, Field


class RoutingProtocolType(str, Enum):
    """Supported routing protocol families."""
    STATIC = "STATIC"
    DEFAULT = "DEFAULT"
    FLOATING_STATIC = "FLOATING_STATIC"
    RIP = "RIP"
    OSPF = "OSPF"
    EIGRP = "EIGRP"


class StaticRouteConfig(BaseModel):
    """Configuration for an individual Cisco IOS static route."""
    destination_network: str = Field(..., description="Target network CIDR or address, or 0.0.0.0")
    netmask: str = Field(..., description="Subnet mask, or 0.0.0.0 for default route")
    next_hop: Optional[str] = Field(default=None, description="Next-hop IPv4 address")
    exit_interface: Optional[str] = Field(default=None, description="Outbound local interface name")
    administrative_distance: int = Field(default=1, ge=1, le=255, description="Administrative distance (1=standard, >1=floating)")
    tag: Optional[int] = Field(default=None, description="Optional route tag for redistribution filtering")
    name: Optional[str] = Field(default=None, description="Descriptive route name/tag in Cisco IOS")
    is_default: bool = Field(default=False, description="True if route represents 0.0.0.0/0 default gateway")
    is_floating: bool = Field(default=False, description="True if route is a secondary/floating backup path")
    description: Optional[str] = Field(default=None, description="Human readable description of the route purpose")


class RIPNetworkConfig(BaseModel):
    """Network statement for RIPv2."""
    network: str = Field(..., description="Classful or major network prefix (e.g. 10.0.0.0, 192.168.1.0)")


class RIPConfig(BaseModel):
    """RIPv2 routing process configuration on a Cisco router."""
    version: int = Field(default=2, description="RIP version (version 2 for classless routing)")
    auto_summary: bool = Field(default=False, description="Automatic classful summarization (default False: no auto-summary)")
    networks: List[str] = Field(default_factory=list, description="Networks declared under router rip")
    passive_interfaces: List[str] = Field(default_factory=list, description="Interfaces suppressed from sending RIP multicasts (LAN edge ports)")
    default_information_originate: bool = Field(default=False, description="Propagate default route to RIP neighbors")
    timers_basic: Optional[Tuple[int, int, int, int]] = Field(
        default=None,
        description="RIP timers: update (30), invalid (180), holddown (180), flush (240)"
    )


class OSPFNetworkConfig(BaseModel):
    """Network statement for OSPFv2 with wildcard mask and area."""
    network: str = Field(..., description="Subnet IPv4 address (e.g. 10.0.12.0)")
    wildcard_mask: str = Field(..., description="Inverse wildcard mask (e.g. 0.0.0.255, 0.0.0.3)")
    area: str = Field(default="0", description="OSPF area identifier (0 for backbone)")


class OSPFConfig(BaseModel):
    """OSPFv2 routing process configuration on a Cisco router."""
    process_id: int = Field(default=1, ge=1, le=65535, description="OSPF process identifier")
    router_id: Optional[str] = Field(default=None, description="32-bit dotted-decimal router ID")
    networks: List[OSPFNetworkConfig] = Field(default_factory=list, description="Subnets announced into OSPF areas")
    passive_interfaces: List[str] = Field(default_factory=list, description="Interfaces where OSPF hello packets are suppressed")
    default_information_originate: bool = Field(default=False, description="Inject default route into OSPF database")
    default_originate_always: bool = Field(default=False, description="Always advertise default route even if absent from RIB")
    reference_bandwidth_mbps: Optional[int] = Field(default=None, description="auto-cost reference-bandwidth in Mbps (e.g. 1000 for GbE)")
    interface_costs: Dict[str, int] = Field(default_factory=dict, description="Custom 'ip ospf cost' per interface name")


class EIGRPNetworkConfig(BaseModel):
    """Network statement for Cisco EIGRP."""
    network: str = Field(..., description="Network IPv4 address (e.g. 10.0.12.0)")
    wildcard_mask: Optional[str] = Field(default=None, description="Optional wildcard mask for CIDR precision")


class EIGRPConfig(BaseModel):
    """EIGRP routing process configuration on a Cisco router."""
    as_number: int = Field(default=100, ge=1, le=65535, description="EIGRP Autonomous System number")
    auto_summary: bool = Field(default=False, description="Automatic classful boundary summarization (default False: no auto-summary)")
    networks: List[EIGRPNetworkConfig] = Field(default_factory=list, description="Networks declared under router eigrp")
    passive_interfaces: List[str] = Field(default_factory=list, description="Interfaces suppressed from sending EIGRP Hellos")
    router_id: Optional[str] = Field(default=None, description="EIGRP router ID")


class RouteRedistributionConfig(BaseModel):
    """Route redistribution directive between protocols."""
    source_protocol: str = Field(..., description="Source protocol: static, connected, ospf, rip, eigrp")
    target_protocol: str = Field(..., description="Target protocol: ospf, rip, eigrp")
    metric: Optional[int] = Field(default=None, description="Seed metric value if required (e.g. RIP metric 1-16, EIGRP k-values)")
    subnets: bool = Field(default=True, description="For OSPF target: include classless subnets")


class RouterRoutingProfile(BaseModel):
    """Complete routing profile for a specific Cisco router in the network."""
    device_id: str
    device_name: str
    device_model: str
    is_multilayer_switch: bool = False
    protocols: List[RoutingProtocolType] = Field(default_factory=list)
    static_routes: List[StaticRouteConfig] = Field(default_factory=list)
    rip_config: Optional[RIPConfig] = None
    ospf_config: Optional[OSPFConfig] = None
    eigrp_config: Optional[EIGRPConfig] = None
    redistributions: List[RouteRedistributionConfig] = Field(default_factory=list)


class RoutingTopologyPlan(BaseModel):
    """Complete network-wide routing plan generated by the Routing Engine."""
    plan_id: str
    project_id: str
    primary_protocol: RoutingProtocolType
    has_backup_routing: bool = False
    router_profiles: Dict[str, RouterRoutingProfile] = Field(default_factory=dict)
    summary_description: str = ""
    warnings: List[str] = Field(default_factory=list)


class RouteTableEntry(BaseModel):
    """Parsed routing entry from Cisco IOS 'show ip route'."""
    protocol_code: str = Field(..., description="IOS code: 'C', 'L', 'S', 'S*', 'R', 'O', 'D', etc.")
    protocol_name: str = Field(..., description="Static, Connected, RIP, OSPF, EIGRP, etc.")
    prefix: str = Field(..., description="CIDR prefix (e.g. 192.168.1.0/24)")
    administrative_distance: Optional[int] = Field(default=None)
    metric: Optional[int] = Field(default=None)
    next_hop: str = Field(..., description="Next-hop IP address or 'directly connected'")
    interface: Optional[str] = Field(default=None, description="Outgoing egress interface name")
    is_candidate_default: bool = False


class OSPFNeighborState(BaseModel):
    """Parsed neighbor entry from 'show ip ospf neighbor'."""
    neighbor_id: str
    priority: int
    state: str  # "FULL/DR", "FULL/BDR", "FULL/DROTHER", "2WAY/DROTHER", "INIT", "EXSTART"
    dead_time: str
    address: str
    interface: str


class EIGRPNeighborState(BaseModel):
    """Parsed neighbor entry from 'show ip eigrp neighbors'."""
    neighbor_ip: str
    interface: str
    hold_time: int
    uptime: str
    srtt_ms: int


class RoutingOperationalState(BaseModel):
    """Live operational routing state gathered from a Cisco router via PTMP CLI."""
    device_name: str
    is_router: bool = True
    installed_routes: List[RouteTableEntry] = Field(default_factory=list)
    active_protocols: List[str] = Field(default_factory=list)
    passive_interfaces: List[str] = Field(default_factory=list)
    ospf_neighbors: List[OSPFNeighborState] = Field(default_factory=list)
    eigrp_neighbors: List[EIGRPNeighborState] = Field(default_factory=list)
    is_converged: bool = False
    discrepancies: List[str] = Field(default_factory=list)

