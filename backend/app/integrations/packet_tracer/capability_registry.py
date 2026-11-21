"""Central Device Capability Registry for Cisco Packet Tracer 9.0.0.

Tracks verified hardware capabilities, supported features, CLI syntax, and verification commands
per device model in the Packet Tracer simulation environment.
"""
from typing import Dict, List, Optional, Tuple, Set
from app.schemas.autonomous import (
    TechnologyFeature,
    DeviceCapabilityModel,
    CapabilityAuditReport,
)
from app.schemas.untm import UNTMTopology


class DeviceCapabilityRegistry:
    """Registry maintaining ground-truth hardware capabilities for Packet Tracer devices."""

    def __init__(self):
        self._registry: Dict[str, DeviceCapabilityModel] = self._init_registry()

    def _init_registry(self) -> Dict[str, DeviceCapabilityModel]:
        """Initialize verified device capabilities."""
        reg: Dict[str, DeviceCapabilityModel] = {}

        # 1. Cisco 2911 Integrated Services Router
        reg["CISCO2911"] = DeviceCapabilityModel(
            model="CISCO2911",
            device_type="router",
            supported_features=[
                TechnologyFeature.STATIC_ROUTING,
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
                TechnologyFeature.ACL,
                TechnologyFeature.DHCP,
                TechnologyFeature.NAT,
                TechnologyFeature.HSRP,
                TechnologyFeature.IPV6,
            ],
            unsupported_features=[
                TechnologyFeature.RAPID_PVST,
                TechnologyFeature.ETHERCHANNEL,
            ],
            verification_commands={
                "INTERFACES": "show ip interface brief",
                "ROUTING_TABLE": "show ip route",
                "STATIC_ROUTES": "show ip route static",
                "OSPF_NEIGHBORS": "show ip ospf neighbor",
                "OSPF_DATABASE": "show ip ospf database",
                "EIGRP_NEIGHBORS": "show ip eigrp neighbors",
                "ACLS": "show access-lists",
                "RUNNING_CONFIG": "show running-config",
            },
            known_limitations=[
                "Does not support hardware Layer 2 switching without HWIC-4ESW card.",
                "Default 3 onboard GigabitEthernet ports (Gig0/0, Gig0/1, Gig0/2).",
            ],
            verification_status="VERIFIED",
        )

        # 2. Cisco 1941 Integrated Services Router
        reg["CISCO1941"] = DeviceCapabilityModel(
            model="CISCO1941",
            device_type="router",
            supported_features=[
                TechnologyFeature.STATIC_ROUTING,
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
                TechnologyFeature.ACL,
                TechnologyFeature.DHCP,
                TechnologyFeature.NAT,
                TechnologyFeature.IPV6,
            ],
            unsupported_features=[
                TechnologyFeature.RAPID_PVST,
                TechnologyFeature.ETHERCHANNEL,
            ],
            verification_commands={
                "INTERFACES": "show ip interface brief",
                "ROUTING_TABLE": "show ip route",
                "STATIC_ROUTES": "show ip route static",
                "OSPF_NEIGHBORS": "show ip ospf neighbor",
                "RUNNING_CONFIG": "show running-config",
            },
            known_limitations=[
                "Default 2 onboard GigabitEthernet ports (Gig0/0, Gig0/1).",
            ],
            verification_status="VERIFIED",
        )

        # 3. Cisco Catalyst 2960-24TT Layer 2 Switch
        reg["2960-24TT"] = DeviceCapabilityModel(
            model="2960-24TT",
            device_type="switch",
            supported_features=[
                TechnologyFeature.VLAN,
                TechnologyFeature.STP,
                TechnologyFeature.RAPID_PVST,
                TechnologyFeature.ETHERCHANNEL,
            ],
            unsupported_features=[
                TechnologyFeature.STATIC_ROUTING,
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
                TechnologyFeature.NAT,
                TechnologyFeature.DHCP,
            ],
            verification_commands={
                "VLANS": "show vlan brief",
                "TRUNKS": "show interfaces trunk",
                "STP": "show spanning-tree",
                "RUNNING_CONFIG": "show running-config",
            },
            known_limitations=[
                "Layer 2 switch only; does not support IP routing or dynamic routing protocols.",
                "Management IP restricted to SVI (interface Vlan1).",
            ],
            verification_status="VERIFIED",
        )

        # 4. Cisco Catalyst 3560-24PS Multilayer Switch
        reg["3560-24PS"] = DeviceCapabilityModel(
            model="3560-24PS",
            device_type="switch",
            supported_features=[
                TechnologyFeature.VLAN,
                TechnologyFeature.STP,
                TechnologyFeature.RAPID_PVST,
                TechnologyFeature.ETHERCHANNEL,
                TechnologyFeature.STATIC_ROUTING,
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
                TechnologyFeature.ACL,
                TechnologyFeature.DHCP,
                TechnologyFeature.HSRP,
                TechnologyFeature.IPV6,
            ],
            unsupported_features=[
                TechnologyFeature.NAT,
            ],
            verification_commands={
                "VLANS": "show vlan brief",
                "TRUNKS": "show interfaces trunk",
                "ROUTING_TABLE": "show ip route",
                "OSPF_NEIGHBORS": "show ip ospf neighbor",
                "RUNNING_CONFIG": "show running-config",
            },
            known_limitations=[
                "Requires 'ip routing' global configuration command before routing is enabled.",
            ],
            verification_status="VERIFIED",
        )

        # 5. Standard PC (PC-PT)
        reg["PC-PT"] = DeviceCapabilityModel(
            model="PC-PT",
            device_type="host",
            supported_features=[
                TechnologyFeature.STATIC_ROUTING,  # Via default gateway
                TechnologyFeature.DHCP,           # As DHCP client
            ],
            unsupported_features=[
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
                TechnologyFeature.VLAN,
                TechnologyFeature.STP,
                TechnologyFeature.RAPID_PVST,
                TechnologyFeature.ETHERCHANNEL,
                TechnologyFeature.ACL,
                TechnologyFeature.NAT,
            ],
            verification_commands={
                "CONFIG": "ipconfig /all",
            },
            known_limitations=[
                "Endpoint host. Configured via desktop GUI or PTMP IPC command line.",
            ],
            verification_status="VERIFIED",
        )

        # 6. Standard Server (Server-PT)
        reg["Server-PT"] = DeviceCapabilityModel(
            model="Server-PT",
            device_type="server",
            supported_features=[
                TechnologyFeature.STATIC_ROUTING,
                TechnologyFeature.DHCP,
            ],
            unsupported_features=[
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
                TechnologyFeature.VLAN,
                TechnologyFeature.STP,
                TechnologyFeature.RAPID_PVST,
                TechnologyFeature.ETHERCHANNEL,
                TechnologyFeature.ACL,
                TechnologyFeature.NAT,
            ],
            verification_commands={
                "CONFIG": "ipconfig /all",
            },
            known_limitations=[
                "Server host with services (HTTP, DNS, DHCP server).",
            ],
            verification_status="VERIFIED",
        )

        return reg

    def normalize_model(self, model: str, device_type: Optional[str] = None) -> str:
        """Map generic model strings or role names to canonical registry model names."""
        m = (model or "").strip().upper()
        dt = (device_type or "").strip().upper()

        if "VIOSL2" in m or "2960" in m or "3650" in m or "SWITCH" in m or "SWITCH" in dt:
            return "2960-24TT"
        if "3560" in m:
            return "3560-24PS"
        if "VIOS" in m or "2911" in m or "1941" in m or "ROUTER" in m or "ROUTER" in dt:
            return "CISCO2911"
        if "SERVER" in m or "DOCKER" in m or "SERVER" in dt:
            return "Server-PT"
        if "PC" in m or "VPC" in m or "HOST" in m or "CLIENT" in m or "PC" in dt or "HOST" in dt:
            return "PC-PT"
        return "CISCO2911"

    def get_device_capability(self, model_or_role: str, device_type: Optional[str] = None) -> DeviceCapabilityModel:
        """Retrieve capability spec for a device model, falling back to canonical model."""
        norm = self.normalize_model(model_or_role, device_type)
        if norm in self._registry:
            return self._registry[norm]
        return self._registry["CISCO2911"]

    def is_feature_supported(self, model_or_role: str, feature: TechnologyFeature, device_type: Optional[str] = None) -> bool:
        """Check whether a specific feature is supported by a device model."""
        cap = self.get_device_capability(model_or_role, device_type)
        return feature in cap.supported_features

    def get_verification_command(self, model_or_role: str, check_type: str) -> Optional[str]:
        """Return CLI verification command for a given device and check type."""
        cap = self.get_device_capability(model_or_role)
        return cap.verification_commands.get(check_type)

    def audit_topology_capabilities(
        self,
        project_id: str,
        topology: UNTMTopology,
        required_features: List[TechnologyFeature],
    ) -> CapabilityAuditReport:
        """Audit an entire topology to determine if all devices support required features."""
        dev_caps: Dict[str, DeviceCapabilityModel] = {}
        supported_objectives: List[str] = []
        unsupported_objectives: List[str] = []
        recommendations: List[str] = []
        is_compatible = True

        for dev in topology.devices:
            canonical = self.normalize_model(dev.model, dev.type)
            cap = self.get_device_capability(canonical)
            dev_caps[dev.id] = cap

            for req in required_features:
                if req in cap.unsupported_features:
                    # For routers vs switches, check if role justifies unsupported
                    if dev.type == "switch" and req in (TechnologyFeature.OSPF, TechnologyFeature.STATIC_ROUTING):
                        # Switches typically don't run OSPF in L2 topologies
                        continue
                    if dev.type in ("pc", "server") and req in (TechnologyFeature.OSPF, TechnologyFeature.VLAN):
                        continue

                    msg = f"Device '{dev.name}' ({cap.model}) does not support feature {req.value}."
                    unsupported_objectives.append(msg)
                    is_compatible = False

        if is_compatible:
            supported_objectives.append("All topology devices are compatible with the specified configuration features.")
        else:
            recommendations.append("Consider upgrading Layer 2 switches to Multilayer Switches (3560) if routing is required.")

        return CapabilityAuditReport(
            project_id=project_id,
            device_capabilities=dev_caps,
            supported_objectives=supported_objectives,
            unsupported_objectives=unsupported_objectives,
            recommendations=recommendations,
            is_compatible=is_compatible,
        )


capability_registry = DeviceCapabilityRegistry()
