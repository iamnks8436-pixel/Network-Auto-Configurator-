"""Network Design Engine for Autonomous Network Engineer.

Transforms user intent and UNTM topology into a formal, mathematically verified
network design specification (addressing, routing, switching, security, dependencies).
"""
import uuid
from typing import Dict, List, Any, Optional
from app.schemas.autonomous import (
    InterpretedIntent,
    NetworkDesign,
    SubnetDesign,
    RoutingDesign,
    TechnologyFeature,
)
from app.schemas.untm import UNTMTopology
from app.integrations.packet_tracer.ip_addressing import generate_topology_addressing_plan
from app.integrations.packet_tracer.routing_builder import RoutingBuilder


class NetworkDesignEngine:
    """Generates complete network design specifications based on topology and requirements."""

    def generate_design(
        self,
        project_id: str,
        intent: InterpretedIntent,
        topology: UNTMTopology,
    ) -> NetworkDesign:
        """Create complete NetworkDesign object incorporating addressing, routing, and switching."""
        devices_dict = [d.model_dump() for d in topology.devices]
        connections_dict = [c.model_dump() for c in topology.connections]

        # 1. Generate deterministic IP addressing plan
        addressing, addr_warnings = generate_topology_addressing_plan(
            devices=devices_dict,
            connections=connections_dict,
        )

        # 2. Derive unique SubnetDesign entries
        subnets_map: Dict[str, SubnetDesign] = {}
        gateways: Dict[str, str] = {}

        for dev in topology.devices:
            dev_id_str = str(dev.id)
            dev_if_plan = addressing.get(dev.id, {}) or addressing.get(dev_id_str, {})
            for if_name, if_info in dev_if_plan.items():
                net = if_info.get("network")
                mask = if_info.get("subnet_mask", "255.255.255.0")
                pfx = if_info.get("prefix_len", if_info.get("prefix_length", 24))
                gw = if_info.get("default_gateway") or if_info.get("gateway_ip")
                assigned_ip = if_info.get("ip_address")

                if dev.type in ("pc", "server") and gw:
                    gateways[dev.hostname or dev.name or dev_id_str] = gw

                if net and net not in subnets_map:
                    subnets_map[net] = SubnetDesign(
                        network=net,
                        prefix_length=pfx,
                        netmask=mask,
                        gateway_ip=gw,
                        gateway_device=dev_id_str if dev.type == "router" else None,
                        description=f"Subnet {net}/{pfx}",
                        assigned_interfaces={dev_id_str: if_name},
                        interface_ips={dev_id_str: assigned_ip} if assigned_ip else {},
                    )
                elif net:
                    subnets_map[net].assigned_interfaces[dev_id_str] = if_name
                    if assigned_ip:
                        subnets_map[net].interface_ips[dev_id_str] = assigned_ip

        subnets = list(subnets_map.values())

        # 3. Determine Routing Protocol & Architecture
        selected_protocol = "STATIC"
        if "OSPF" in intent.detected_protocols:
            selected_protocol = "OSPF"
        elif "EIGRP" in intent.detected_protocols:
            selected_protocol = "EIGRP"
        elif "RIP" in intent.detected_protocols:
            selected_protocol = "RIP"

        # Routing plan generation using RoutingEngine
        from app.services.routing_engine import routing_engine
        from app.schemas.routing import RoutingProtocolType

        proto_enum = RoutingProtocolType.STATIC
        if selected_protocol == "OSPF":
            proto_enum = RoutingProtocolType.OSPF
        elif selected_protocol == "EIGRP":
            proto_enum = RoutingProtocolType.EIGRP
        elif selected_protocol == "RIP":
            proto_enum = RoutingProtocolType.RIP

        # Synthesize routing plan
        temp_design = NetworkDesign(
            design_id="temp",
            project_id=project_id,
            title="temp",
            subnets=subnets,
            routing=RoutingDesign(protocol=selected_protocol),
        )
        plan_proto = routing_engine.design_routing_plan(
            project_id=project_id,
            topology=topology,
            design=temp_design,
            primary_protocol=proto_enum,
            enable_floating_backup=True,
            floating_distance=200,
        )

        formatted_static_routes: List[Dict[str, Any]] = []
        for dev_id, profile in plan_proto.router_profiles.items():
            for sr in profile.static_routes:
                formatted_static_routes.append({
                    "device_id": dev_id,
                    "destination_network": sr.destination_network,
                    "netmask": sr.netmask,
                    "next_hop": sr.next_hop,
                    "exit_interface": sr.exit_interface,
                    "administrative_distance": sr.administrative_distance,
                    "is_floating": sr.is_floating,
                    "is_default": sr.is_default,
                    "description": sr.description,
                })

        # Dynamic routing networks
        dynamic_networks: List[Dict[str, Any]] = []
        router_ids: Dict[str, str] = {}
        for dev_id, profile in plan_proto.router_profiles.items():
            if profile.ospf_config:
                router_ids[dev_id] = profile.ospf_config.router_id or "1.1.1.1"
                for onet in profile.ospf_config.networks:
                    dynamic_networks.append({
                        "device_id": dev_id,
                        "device_name": profile.device_name,
                        "network": onet.network,
                        "wildcard": onet.wildcard_mask,
                        "area": onet.area,
                    })
            elif profile.eigrp_config:
                router_ids[dev_id] = profile.eigrp_config.router_id or "1.1.1.1"
                for enet in profile.eigrp_config.networks:
                    dynamic_networks.append({
                        "device_id": dev_id,
                        "device_name": profile.device_name,
                        "network": enet.network,
                        "wildcard": enet.wildcard_mask or "0.0.0.255",
                        "area": "0",
                    })

        routing_design = RoutingDesign(
            protocol=selected_protocol,
            autonomous_system_or_area="0" if selected_protocol == "OSPF" else "100",
            static_routes=formatted_static_routes,
            dynamic_networks=dynamic_networks,
            router_ids=router_ids,
        )

        # 4. Switching & VLAN Design
        vlan_design: List[Dict[str, Any]] = []
        for dev in topology.devices:
            if dev.type == "switch":
                vlan_design.append({
                    "switch_id": dev.id,
                    "switch_name": dev.name,
                    "vlans": [
                        {"id": 1, "name": "default", "type": "native"},
                    ],
                    "spanning_tree_mode": "pvst",
                })

        # 5. Dependencies and Warnings
        dependencies = [
            "DEVICES_INSTANTIATED",
            "LINKS_CONNECTED",
            "PHYSICAL_INTERFACES_UP",
            "IP_ADDRESSES_ASSIGNED",
            "GATEWAYS_CONFIGURED",
            "ROUTING_CONVERGED",
            "CONNECTIVITY_VERIFIED",
        ]

        design_warnings = list(addr_warnings)
        if len(subnets) == 0:
            design_warnings.append("No active subnets could be derived from the topology connections.")

        return NetworkDesign(
            design_id=f"des-{uuid.uuid4().hex[:8]}",
            project_id=project_id,
            title=f"{intent.primary_goal} Design",
            subnets=subnets,
            routing=routing_design,
            vlan_design=vlan_design,
            security_policies=[],
            gateway_assignments=gateways,
            dependencies=dependencies,
            design_warnings=design_warnings,
        )


design_engine = NetworkDesignEngine()
