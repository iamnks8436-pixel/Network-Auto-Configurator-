"""Configuration planning engine for generating structured Packet Tracer configuration blueprints."""
from typing import Dict, List, Tuple, Set, Optional, Any
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.models.project import Project
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ip_addressing import (
    validate_ipv4,
    validate_subnet_mask,
    cidr_to_netmask,
    is_network_or_broadcast,
    generate_topology_addressing_plan,
)
from app.integrations.packet_tracer.ios_command_builder import IOSCommandBuilder
from app.integrations.packet_tracer.routing_builder import RoutingBuilder
from app.integrations.packet_tracer.switch_configuration import SwitchConfigurationPlanner
from app.schemas.packet_tracer import (
    PTMPConfigPreviewResponse,
    PTMPDeviceConfigPlan,
    PTMPInterfaceConfigItem,
    PTMPStaticRouteItem,
)


class PacketTracerConfigurationPlanner:
    """Produces verified, validated network configuration plans from UNTM topology."""

    def __init__(self, ipc_client: PTMPClient):
        self.ipc_client = ipc_client

    def plan_configuration(
        self,
        project_id: str,
        db: Session,
        generate_missing_addressing: bool = True,
        save_to_startup: bool = True,
    ) -> PTMPConfigPreviewResponse:
        """Create a complete network configuration blueprint for a project."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project '{project_id}' not found.")

        topology_data = project.topology_data or {}
        devices_list: List[Dict[str, Any]] = topology_data.get("devices", [])
        connections_list: List[Dict[str, Any]] = topology_data.get("connections", [])
        metadata = topology_data.get("metadata", {})

        global_warnings: List[str] = []

        # 1. Retrieve Task 08 device mappings
        pt_device_meta = metadata.get("packet_tracer_devices", {})
        device_mappings = pt_device_meta.get("mappings", {})

        # 2. Retrieve Task 09 link mappings
        pt_link_meta = metadata.get("packet_tracer_links", {})
        link_mappings = pt_link_meta.get("mappings", {})

        # Check device readiness
        devices_ready = bool(device_mappings) and len(device_mappings) >= len(devices_list)
        if not devices_ready:
            global_warnings.append("Devices have not been instantiated in Packet Tracer yet. Build devices first (Task 08).")

        # Check link readiness
        links_ready = bool(link_mappings) and len(link_mappings) >= len(connections_list)
        if not links_ready:
            global_warnings.append("Cables have not been connected in Packet Tracer yet. Build links first (Task 09).")

        # Map UNTM device ID -> Packet Tracer assigned/final name and model
        device_lookup: Dict[str, Dict[str, Any]] = {}
        for dev in devices_list:
            dev_id = str(dev.get("id"))
            m = device_mappings.get(dev_id, {})
            pt_name = m.get("pt_final_name") or m.get("pt_assigned_name") or dev.get("hostname") or f"Dev_{dev_id}"
            pt_model = m.get("pt_model") or dev.get("model") or "unknown"
            role = str(dev.get("device_role") or "unknown").lower()
            device_lookup[dev_id] = {
                "dev": dev,
                "pt_name": pt_name,
                "pt_model": pt_model,
                "role": role,
            }

        # Resolved ports mapping from Task 09 (dev_id -> {untm_interface_name: resolved_port_name})
        resolved_ports: Dict[str, Dict[str, str]] = {dev_id: {} for dev_id in device_lookup}
        for conn in connections_list:
            c_id = conn.get("id")
            lm = link_mappings.get(c_id, {})
            s_dev_id = str(conn.get("source_device_id"))
            d_dev_id = str(conn.get("destination_device_id") or conn.get("target_device_id"))
            s_if = conn.get("source_interface")
            d_if = conn.get("destination_interface") or conn.get("target_interface")

            if lm:
                resolved_src = lm.get("source_port")
                resolved_dst = lm.get("dest_port")
                if s_dev_id in resolved_ports and s_if and resolved_src:
                    resolved_ports[s_dev_id][s_if] = resolved_src
                if d_dev_id in resolved_ports and d_if and resolved_dst:
                    resolved_ports[d_dev_id][d_if] = resolved_dst
            else:
                # Fallback to interface name if not yet mapped
                if s_dev_id in resolved_ports and s_if:
                    resolved_ports[s_dev_id][s_if] = s_if
                if d_dev_id in resolved_ports and d_if:
                    resolved_ports[d_dev_id][d_if] = d_if

        # 3. Check for existing IP addressing in UNTM
        has_existing_addressing = False
        for dev in devices_list:
            for iface in dev.get("interfaces", []):
                if iface.get("ip_address") or iface.get("ipv4_address"):
                    has_existing_addressing = True
                    break
            if has_existing_addressing:
                break

        addressing_plan: Dict[str, Dict[str, Any]] = {}
        addressing_generated = False

        if not has_existing_addressing:
            if generate_missing_addressing:
                addressing_plan, plan_warnings = generate_topology_addressing_plan(
                    devices=devices_list,
                    connections=connections_list,
                    link_mappings=link_mappings,
                )
                global_warnings.extend(plan_warnings)
                addressing_generated = True
            else:
                global_warnings.append("Source UNTM topology has no IP addressing, and automated addressing generation was disabled.")
        else:
            # Extract addressing directly from UNTM interfaces
            for dev in devices_list:
                dev_id = str(dev.get("id"))
                addressing_plan[dev_id] = {}
                for iface in dev.get("interfaces", []):
                    if_name = iface.get("name")
                    ip = iface.get("ipv4_address") or iface.get("ip_address")
                    pref = iface.get("ipv4_prefix_len")
                    mask = cidr_to_netmask(pref) if pref else "255.255.255.0"
                    if ip:
                        addressing_plan[dev_id][if_name] = {
                            "ip_address": ip,
                            "subnet_mask": mask,
                            "prefix_len": pref or 24,
                            "default_gateway": dev.get("metadata", {}).get("default_gateway"),
                        }

        # 4. Routing calculation for routers
        router_devs = [dev for dev in devices_list if "router" in str(dev.get("device_role", "")).lower()]
        static_routes_by_router = RoutingBuilder.calculate_static_routes(
            routers=router_devs,
            addressing_plan=addressing_plan,
            connections=connections_list,
        )

        # 5. Build device configuration plans
        device_plans: List[PTMPDeviceConfigPlan] = []
        assigned_ips: Set[str] = set()

        for dev in devices_list:
            dev_id = str(dev.get("id"))
            info = device_lookup[dev_id]
            role = info["role"]
            pt_name = info["pt_name"]
            pt_model = info["pt_model"]
            is_router = "router" in role
            is_switch = "switch" in role
            is_end_host = ("host" in role or "server" in role or "pc" in role)
            is_cisco_ios = (is_router or is_switch)

            interface_items: List[PTMPInterfaceConfigItem] = []
            commands: List[str] = []
            device_routes: List[PTMPStaticRouteItem] = []
            device_vlans: List[Dict[str, Any]] = []
            dev_gateway: Optional[str] = None

            # --- ROUTER CONFIGURATION ---
            if is_router:
                # Add interfaces
                for iface in dev.get("interfaces", []):
                    if_name = iface.get("name")
                    port_name = resolved_ports.get(dev_id, {}).get(if_name, if_name)
                    addr_info = addressing_plan.get(dev_id, {}).get(if_name, {})

                    ip_addr = addr_info.get("ip_address")
                    sub_mask = addr_info.get("subnet_mask", "255.255.255.0")

                    if ip_addr:
                        # Validation checks
                        if ip_addr in assigned_ips:
                            global_warnings.append(f"Duplicate IP detected: {ip_addr} on {pt_name}:{port_name}")
                        assigned_ips.add(ip_addr)

                        if is_network_or_broadcast(ip_addr, sub_mask):
                            global_warnings.append(f"Warning: IP {ip_addr} is network or broadcast address on {pt_name}:{port_name}")

                        interface_items.append(
                            PTMPInterfaceConfigItem(
                                port_name=port_name,
                                untm_name=if_name,
                                ip_address=ip_addr,
                                subnet_mask=sub_mask,
                                prefix_len=addr_info.get("prefix_len", 24),
                                port_mode="routed",
                                status="pending",
                            )
                        )

                        # Generate IOS commands for this router interface
                        commands.extend(
                            IOSCommandBuilder.build_router_interface_commands(
                                port_name=port_name,
                                ip_address=ip_addr,
                                subnet_mask=sub_mask,
                                description=f"NAC Link to {addr_info.get('segment_name', '')}".strip(),
                                no_shutdown=True,
                            )
                        )

                # Add static routes
                r_routes = static_routes_by_router.get(dev_id, [])
                for r in r_routes:
                    device_routes.append(
                        PTMPStaticRouteItem(
                            network=r["network"],
                            subnet_mask=r["subnet_mask"],
                            next_hop=r["next_hop"],
                            description=r.get("description"),
                            status="pending",
                        )
                    )
                if device_routes:
                    commands.extend(IOSCommandBuilder.build_static_route_commands(r_routes))

                commands.append("end")
                if save_to_startup:
                    commands.extend(IOSCommandBuilder.build_save_commands())

            # --- SWITCH CONFIGURATION ---
            elif is_switch:
                sw_plan = SwitchConfigurationPlanner.plan_switch_configuration(
                    switch_dev=dev,
                    connections=connections_list,
                    device_lookup={str(d.get("id")): d for d in devices_list},
                    addressing_plan=addressing_plan,
                    resolved_ports=resolved_ports,
                )
                device_vlans = sw_plan["vlans"]
                commands = sw_plan["commands"]

                # Populate interface items for access and trunk ports
                for ap in sw_plan["access_ports"]:
                    interface_items.append(
                        PTMPInterfaceConfigItem(
                            port_name=ap["port"],
                            vlan_id=ap["vlan_id"],
                            port_mode="access",
                            status="pending",
                        )
                    )
                for tp in sw_plan["trunk_ports"]:
                    interface_items.append(
                        PTMPInterfaceConfigItem(
                            port_name=tp["port"],
                            vlan_id=tp["native_vlan"],
                            port_mode="trunk",
                            status="pending",
                        )
                    )
                if sw_plan.get("management"):
                    mgmt = sw_plan["management"]
                    interface_items.append(
                        PTMPInterfaceConfigItem(
                            port_name="Vlan1",
                            ip_address=mgmt["ip_address"],
                            subnet_mask=mgmt["subnet_mask"],
                            prefix_len=24,
                            port_mode="svi_management",
                            status="pending",
                        )
                    )
                    dev_gateway = mgmt.get("default_gateway")

            # --- END HOST (PC / SERVER) CONFIGURATION ---
            elif is_end_host:
                for iface in dev.get("interfaces", []):
                    if_name = iface.get("name")
                    port_name = resolved_ports.get(dev_id, {}).get(if_name, "FastEthernet0")
                    addr_info = addressing_plan.get(dev_id, {}).get(if_name, {})

                    ip_addr = addr_info.get("ip_address")
                    sub_mask = addr_info.get("subnet_mask", "255.255.255.0")
                    gw = addr_info.get("default_gateway")
                    dev_gateway = gw

                    if ip_addr:
                        if ip_addr in assigned_ips:
                            global_warnings.append(f"Duplicate IP detected: {ip_addr} on {pt_name}:{port_name}")
                        assigned_ips.add(ip_addr)

                        interface_items.append(
                            PTMPInterfaceConfigItem(
                                port_name=port_name,
                                untm_name=if_name,
                                ip_address=ip_addr,
                                subnet_mask=sub_mask,
                                prefix_len=addr_info.get("prefix_len", 24),
                                port_mode="host_ip",
                                status="pending",
                            )
                        )

            device_plans.append(
                PTMPDeviceConfigPlan(
                    untm_device_id=dev_id,
                    pt_device_name=pt_name,
                    hostname=dev.get("hostname", pt_name),
                    device_role=role,
                    model_name=pt_model,
                    is_cisco_ios=is_cisco_ios,
                    is_end_host=is_end_host,
                    interfaces=interface_items,
                    static_routes=device_routes,
                    vlans=device_vlans,
                    default_gateway=dev_gateway,
                    commands=commands,
                    status="pending",
                )
            )

        return PTMPConfigPreviewResponse(
            project_id=project.id,
            project_name=project.name,
            ipc_ready=self.ipc_client.is_ipc_ready,
            devices_ready=devices_ready,
            links_ready=links_ready,
            total_devices=len(device_plans),
            addressing_generated=addressing_generated,
            devices=device_plans,
            warnings=global_warnings,
        )

