"""Configuration Compiler and Modular Provider Architecture for Autonomous Network Engineer.

Transforms validated NetworkDesign into a dependency-ordered DeploymentPlan using
registered technology providers (Static, OSPF, EIGRP, RIP, VLAN, PVST, ACL, DHCP, NAT).
"""
import uuid
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Type
from app.schemas.autonomous import (
    TechnologyFeature,
    NetworkDesign,
    DeploymentPlan,
    ConfigurationOperation,
    AutonomyMode,
)
from app.schemas.untm import UNTMTopology, DeviceModel as UNTMDevice
from app.integrations.packet_tracer.capability_registry import capability_registry
from app.integrations.packet_tracer.ios_command_builder import IOSCommandBuilder


class BaseConfigurationProvider(ABC):
    """Abstract base class for all modular technology configuration providers."""

    @property
    @abstractmethod
    def feature(self) -> TechnologyFeature:
        """The specific technology feature managed by this provider."""
        pass

    @property
    @abstractmethod
    def supported_device_types(self) -> List[str]:
        """List of supported device types (e.g. ['router', 'switch', 'host'])."""
        pass

    @abstractmethod
    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        """Generate atomic configuration operations for a given device."""
        pass

    def validate_capability(self, device: UNTMDevice) -> List[str]:
        """Check whether the target device model supports this provider's feature."""
        norm_model = capability_registry.normalize_model(device.model, device.type)
        if not capability_registry.is_feature_supported(norm_model, self.feature, device.type):
            return [
                f"Device '{device.name or device.hostname}' ({device.model}) does not support capability {self.feature.value}."
            ]
        return []


class InterfaceConfigProvider(BaseConfigurationProvider):
    """Generates base interface IP addressing and 'no shutdown' operations."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.STATIC_ROUTING

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        ops: List[ConfigurationOperation] = []

        if device.type == "router":
            dev_id_str = str(device.id)
            for subnet in design.subnets:
                if dev_id_str in subnet.assigned_interfaces:
                    iface_name = subnet.assigned_interfaces[dev_id_str]
                    ip_to_assign = subnet.interface_ips.get(dev_id_str)
                    if not ip_to_assign and str(subnet.gateway_device) == dev_id_str:
                        ip_to_assign = subnet.gateway_ip

                    if ip_to_assign:
                        cmds = ["configure terminal"]
                        cmds.extend(
                            IOSCommandBuilder.build_router_interface_commands(
                                port_name=iface_name,
                                ip_address=ip_to_assign,
                                subnet_mask=subnet.netmask,
                                description=f"Link to {subnet.description}",
                                no_shutdown=True,
                            )
                        )
                        cmds.extend(["end", "write memory"])
                        ops.append(
                            ConfigurationOperation(
                                operation_id=f"op-{uuid.uuid4().hex[:8]}",
                                device_id=dev_id_str,
                                device_name=device.name or device.hostname or dev_id_str,
                                device_model=device.model or "CISCO2911",
                                technology=TechnologyFeature.STATIC_ROUTING,
                                interface_name=iface_name,
                                objective_description=f"Configure IP {ip_to_assign}/{subnet.prefix_length} on {iface_name}",
                                commands=cmds,
                                prerequisites=["DEVICE_ONLINE"],
                                verification_command="show ip interface brief",
                                expected_output_pattern=f"{iface_name}.*up.*up",
                            )
                        )
        return ops


class StaticRoutingProvider(BaseConfigurationProvider):
    """Generates standard, default, and floating static route configurations."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.STATIC_ROUTING

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        if design.routing.protocol not in ("STATIC", "DEFAULT", "FLOATING_STATIC") or device.type != "router":
            return []

        # Find static routes for this device
        dev_id_str = str(device.id)
        dev_routes = [
            r for r in design.routing.static_routes if str(r.get("device_id")) == dev_id_str
        ]
        if not dev_routes:
            return []

        routes_data = [
            {
                "network": r.get("destination_network", ""),
                "subnet_mask": r.get("netmask", ""),
                "next_hop": r.get("next_hop", ""),
                "exit_interface": r.get("exit_interface"),
                "administrative_distance": r.get("administrative_distance", 1),
                "name": r.get("name"),
            }
            for r in dev_routes
        ]
        cmds = ["configure terminal"]
        cmds.extend(IOSCommandBuilder.build_static_route_commands(routes_data))
        cmds.extend(["end", "write memory"])

        has_floating = any(r.get("administrative_distance", 1) > 1 for r in routes_data)
        desc = f"Deploy {len(routes_data)} static routes on {device.name or device.hostname}"
        if has_floating:
            desc += " (including floating backup routes)"

        return [
            ConfigurationOperation(
                operation_id=f"op-{uuid.uuid4().hex[:8]}",
                device_id=device.id,
                device_name=device.name,
                device_model=device.model or "CISCO2911",
                technology=TechnologyFeature.STATIC_ROUTING,
                objective_description=desc,
                commands=cmds,
                prerequisites=["INTERFACES_UP"],
                verification_command="show ip route static",
                expected_output_pattern="S",
            )
        ]


class OSPFProvider(BaseConfigurationProvider):
    """Generates OSPFv2 dynamic routing configurations with passive interfaces and area metrics."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.OSPF

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        if design.routing.protocol != "OSPF" or device.type != "router":
            return []

        dev_nets = [
            n for n in design.routing.dynamic_networks if str(n.get("device_id")) == str(device.id)
        ]
        if not dev_nets:
            return []

        from app.services.routing_engine import routing_engine
        _, access_ifs = routing_engine.classify_interfaces(device, topology)

        router_id = design.routing.router_ids.get(device.id, "1.1.1.1")
        cmds = ["configure terminal"]
        cmds.extend(
            IOSCommandBuilder.build_ospf_commands(
                process_id=1,
                router_id=router_id,
                networks=dev_nets,
                passive_interfaces=access_ifs,
                default_information_originate=False,
                reference_bandwidth_mbps=1000,
            )
        )
        cmds.extend(["end", "write memory"])

        return [
            ConfigurationOperation(
                operation_id=f"op-{uuid.uuid4().hex[:8]}",
                device_id=device.id,
                device_name=device.name,
                device_model=device.model or "CISCO2911",
                technology=TechnologyFeature.OSPF,
                objective_description=f"Configure OSPF Area 0 on {device.name} (Router-ID: {router_id}, {len(access_ifs)} passive LAN interfaces)",
                commands=cmds,
                prerequisites=["INTERFACES_UP"],
                verification_command="show ip ospf neighbor",
                expected_output_pattern="FULL",
            )
        ]


class EIGRPProvider(BaseConfigurationProvider):
    """Generates EIGRP dynamic routing configurations with passive interfaces."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.EIGRP

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        if design.routing.protocol != "EIGRP" or device.type != "router":
            return []

        as_num = int(design.routing.autonomous_system_or_area or 100)
        from app.services.routing_engine import routing_engine
        _, access_ifs = routing_engine.classify_interfaces(device, topology)

        dev_nets = [
            n for n in design.routing.dynamic_networks if str(n.get("device_id")) == str(device.id)
        ]
        router_id = design.routing.router_ids.get(device.id, "1.1.1.1")

        cmds = ["configure terminal"]
        cmds.extend(
            IOSCommandBuilder.build_eigrp_commands(
                as_number=as_num,
                auto_summary=False,
                networks=dev_nets,
                passive_interfaces=access_ifs,
                router_id=router_id,
            )
        )
        cmds.extend(["end", "write memory"])

        return [
            ConfigurationOperation(
                operation_id=f"op-{uuid.uuid4().hex[:8]}",
                device_id=device.id,
                device_name=device.name,
                device_model=device.model or "CISCO2911",
                technology=TechnologyFeature.EIGRP,
                objective_description=f"Configure EIGRP AS {as_num} on {device.name} (no auto-summary, {len(access_ifs)} passive LAN interfaces)",
                commands=cmds,
                prerequisites=["INTERFACES_UP"],
                verification_command="show ip eigrp neighbors",
            )
        ]


class RIPProvider(BaseConfigurationProvider):
    """Generates RIPv2 classless dynamic routing configurations."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.RIP

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        if design.routing.protocol != "RIP" or device.type != "router":
            return []

        from app.services.routing_engine import routing_engine
        _, access_ifs = routing_engine.classify_interfaces(device, topology)

        # Collect unique networks attached to this router
        dev_id_str = str(device.id)
        rip_nets = []
        for s in design.subnets:
            if dev_id_str in s.assigned_interfaces:
                rip_nets.append(s.network)

        cmds = ["configure terminal"]
        cmds.extend(
            IOSCommandBuilder.build_rip_commands(
                version=2,
                auto_summary=False,
                networks=sorted(list(set(rip_nets))),
                passive_interfaces=access_ifs,
                default_information_originate=False,
            )
        )
        cmds.extend(["end", "write memory"])

        return [
            ConfigurationOperation(
                operation_id=f"op-{uuid.uuid4().hex[:8]}",
                device_id=device.id,
                device_name=device.name,
                device_model=device.model or "CISCO2911",
                technology=TechnologyFeature.RIP,
                objective_description=f"Configure RIPv2 on {device.name} (no auto-summary, {len(access_ifs)} passive LAN interfaces)",
                commands=cmds,
                prerequisites=["INTERFACES_UP"],
                verification_command="show ip protocols",
            )
        ]


class VLANProvider(BaseConfigurationProvider):
    """VLAN and Trunking Provider interface (expanded in Task 16)."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.VLAN

    @property
    def supported_device_types(self) -> List[str]:
        return ["switch"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        # Basic VTP / VLAN 1 verification operation for switches
        if device.type != "switch":
            return []
        cmds = ["configure terminal", "spanning-tree mode pvst", "end", "write memory"]
        return [
            ConfigurationOperation(
                operation_id=f"op-{uuid.uuid4().hex[:8]}",
                device_id=device.id,
                device_name=device.name,
                device_model=device.model or "2960-24TT",
                technology=TechnologyFeature.VLAN,
                objective_description=f"Initialize base switching configuration on {device.name}",
                commands=cmds,
                prerequisites=["DEVICE_ONLINE"],
                verification_command="show vlan brief",
                expected_output_pattern="default",
            )
        ]


class RapidPVSTProvider(BaseConfigurationProvider):
    """Rapid PVST+ Provider interface (expanded in Task 17)."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.RAPID_PVST

    @property
    def supported_device_types(self) -> List[str]:
        return ["switch"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        if device.type != "switch":
            return []
        return []


class ACLProvider(BaseConfigurationProvider):
    """Access Control List Provider interface (expanded in Task 18)."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.ACL

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        return []


class DHCPProvider(BaseConfigurationProvider):
    """DHCP Server Provider interface (expanded in Task 19)."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.DHCP

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        return []


class NATProvider(BaseConfigurationProvider):
    """Network Address Translation Provider interface (expanded in Task 20)."""

    @property
    def feature(self) -> TechnologyFeature:
        return TechnologyFeature.NAT

    @property
    def supported_device_types(self) -> List[str]:
        return ["router"]

    def generate_operations(
        self,
        device: UNTMDevice,
        design: NetworkDesign,
        topology: UNTMTopology,
    ) -> List[ConfigurationOperation]:
        return []


class ConfigurationCompiler:
    """Coordinates modular providers to generate a dependency-ordered DeploymentPlan."""

    def __init__(self):
        self._providers: List[BaseConfigurationProvider] = [
            InterfaceConfigProvider(),
            VLANProvider(),
            RapidPVSTProvider(),
            StaticRoutingProvider(),
            OSPFProvider(),
            EIGRPProvider(),
            RIPProvider(),
            ACLProvider(),
            DHCPProvider(),
            NATProvider(),
        ]

    def register_provider(self, provider: BaseConfigurationProvider):
        """Register an additional technology provider."""
        self._providers.append(provider)

    def compile_plan(
        self,
        project_id: str,
        design: NetworkDesign,
        topology: UNTMTopology,
        autonomy_mode: AutonomyMode = AutonomyMode.APPROVAL_REQUIRED,
    ) -> DeploymentPlan:
        """Compile complete DeploymentPlan ordered by strict configuration dependencies."""
        operations: List[ConfigurationOperation] = []
        validation_errors: List[str] = []
        validation_warnings: List[str] = []

        # 1. Generate operations from each provider
        for provider in self._providers:
            for dev in topology.devices:
                # Check capability
                cap_errors = provider.validate_capability(dev)
                # Only log error if provider actually targets this device type
                if dev.type in provider.supported_device_types and cap_errors:
                    validation_errors.extend(cap_errors)
                    continue

                dev_ops = provider.generate_operations(dev, design, topology)
                operations.extend(dev_ops)

        # 2. Dependency Ordering
        # Order:
        # Phase 1: Switching (VLAN)
        # Phase 2: Interfaces (IP addressing / no shutdown)
        # Phase 3: Routing (Static, OSPF, EIGRP, RIP)
        # Phase 4: Security (ACL)
        def sort_key(op: ConfigurationOperation) -> int:
            if op.technology == TechnologyFeature.VLAN:
                return 10
            if op.technology == TechnologyFeature.RAPID_PVST:
                return 20
            if op.technology == TechnologyFeature.STATIC_ROUTING and op.interface_name:
                return 30
            if op.technology in (
                TechnologyFeature.STATIC_ROUTING,
                TechnologyFeature.OSPF,
                TechnologyFeature.EIGRP,
                TechnologyFeature.RIP,
            ):
                return 40
            if op.technology == TechnologyFeature.ACL:
                return 50
            return 60

        ordered_ops = sorted(operations, key=sort_key)
        total_ops = len(ordered_ops)
        est_duration = total_ops * 2.5  # ~2.5s per operation on Packet Tracer terminal line

        is_validated = len(validation_errors) == 0

        return DeploymentPlan(
            plan_id=f"plan-{uuid.uuid4().hex[:8]}",
            project_id=project_id,
            autonomy_mode=autonomy_mode,
            operations=ordered_ops,
            total_operations=total_ops,
            estimated_duration_seconds=est_duration,
            is_validated=is_validated,
            validation_errors=validation_errors,
            validation_warnings=validation_warnings,
        )

    def compile_deployment_plan(
        self,
        design: NetworkDesign,
        topology: UNTMTopology,
        autonomy_mode: AutonomyMode = AutonomyMode.APPROVAL_REQUIRED,
    ) -> DeploymentPlan:
        """Convenience alias for compile_plan using design.project_id."""
        return self.compile_plan(
            project_id=design.project_id,
            design=design,
            topology=topology,
            autonomy_mode=autonomy_mode,
        )


configuration_compiler = ConfigurationCompiler()
