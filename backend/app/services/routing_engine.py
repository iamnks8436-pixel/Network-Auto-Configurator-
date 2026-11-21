"""Advanced Cisco Routing Protocol Automation Engine.

Orchestrates the intelligent design, boundary classification (access vs transit),
passive-interface determination, and command generation for:
- Standard, Default, and Floating Static Routing
- RIPv2 Classless Routing
- OSPFv2 Single- and Multi-Area Routing
- EIGRP Classic Routing
- Cross-Protocol Route Redistribution
"""
import ipaddress
import uuid
from typing import Dict, List, Tuple, Set, Any, Optional
from app.core.logging import logger
from app.schemas.untm import UNTMTopology, DeviceModel as UNTMDevice
from app.schemas.autonomous import (
    NetworkDesign,
    SubnetDesign,
    TechnologyFeature,
)
from app.schemas.routing import (
    RoutingProtocolType,
    StaticRouteConfig,
    RIPConfig,
    OSPFConfig,
    OSPFNetworkConfig,
    EIGRPConfig,
    EIGRPNetworkConfig,
    RouteRedistributionConfig,
    RouterRoutingProfile,
    RoutingTopologyPlan,
)
from app.integrations.packet_tracer.ios_command_builder import IOSCommandBuilder


class RoutingEngine:
    """Core intelligence engine for designing and synthesizing Cisco routing protocol configurations."""

    @staticmethod
    def classify_interfaces(
        device: UNTMDevice,
        topology: UNTMTopology,
    ) -> Tuple[List[str], List[str]]:
        """Classify a router's interfaces into (transit_interfaces, access_interfaces).

        - transit_interfaces: Connect to another router (where dynamic routing packets must flow).
        - access_interfaces: Connect to switches, PCs, or Servers (where passive-interface should be applied).
        """
        router_ids = {str(d.id) for d in topology.devices if d.type == "router"}
        dev_id_str = str(device.id)

        transit_ifs: List[str] = []
        access_ifs: List[str] = []

        for conn in topology.connections:
            src_id = str(conn.source_device_id)
            dst_id = str(conn.destination_device_id or conn.target_device_id)
            src_if = conn.source_interface
            dst_if = conn.destination_interface or conn.target_interface

            if src_id == dev_id_str:
                if dst_id in router_ids:
                    transit_ifs.append(src_if)
                else:
                    access_ifs.append(src_if)
            elif dst_id == dev_id_str:
                if src_id in router_ids:
                    transit_ifs.append(dst_if)
                else:
                    access_ifs.append(dst_if)

        return sorted(list(set(transit_ifs))), sorted(list(set(access_ifs)))

    @staticmethod
    def calculate_wildcard_mask(netmask_or_prefix: Any) -> str:
        """Convert netmask (e.g. '255.255.255.0') or prefix length (24) to Cisco wildcard mask."""
        try:
            if isinstance(netmask_or_prefix, int) or (isinstance(netmask_or_prefix, str) and netmask_or_prefix.isdigit()):
                net = ipaddress.IPv4Network(f"0.0.0.0/{netmask_or_prefix}")
                return str(net.hostmask)
            else:
                net = ipaddress.IPv4Network(f"0.0.0.0/{netmask_or_prefix}")
                return str(net.hostmask)
        except Exception:
            return "0.0.0.255"

    def design_routing_plan(
        self,
        project_id: str,
        topology: UNTMTopology,
        design: NetworkDesign,
        primary_protocol: RoutingProtocolType = RoutingProtocolType.STATIC,
        enable_floating_backup: bool = True,
        floating_distance: int = 200,
        enable_passive_interfaces: bool = True,
        custom_redistributions: Optional[List[RouteRedistributionConfig]] = None,
    ) -> RoutingTopologyPlan:
        """Synthesize a complete multi-router routing topology plan."""
        routers = [d for d in topology.devices if d.type == "router"]
        router_profiles: Dict[str, RouterRoutingProfile] = {}
        warnings: List[str] = []

        if not routers:
            return RoutingTopologyPlan(
                plan_id=f"rtp-{uuid.uuid4().hex[:8]}",
                project_id=project_id,
                primary_protocol=primary_protocol,
                warnings=["No router devices found in topology."],
            )

        # 1. Map router adjacency graph: (router_id, neighbor_router_id) -> (neighbor_ip, local_if, remote_if)
        adj_graph: Dict[str, List[Tuple[str, str, str]]] = {str(r.id): [] for r in routers}
        router_id_set = {str(r.id) for r in routers}

        # Interface addressing lookup: device_id -> {if_name: ip}
        dev_if_ips: Dict[str, Dict[str, str]] = {str(r.id): {} for r in routers}
        dev_subnets: Dict[str, Set[str]] = {str(r.id): set() for r in routers}

        for s in design.subnets:
            for d_id, if_name in s.assigned_interfaces.items():
                if d_id in router_id_set:
                    ip = s.interface_ips.get(d_id)
                    if ip:
                        dev_if_ips[d_id][if_name] = ip
                        dev_subnets[d_id].add(s.network)

        for conn in topology.connections:
            s_id = str(conn.source_device_id)
            d_id = str(conn.destination_device_id or conn.target_device_id)
            s_if = conn.source_interface
            d_if = conn.destination_interface or conn.target_interface

            if s_id in router_id_set and d_id in router_id_set:
                dst_ip = dev_if_ips.get(d_id, {}).get(d_if)
                src_ip = dev_if_ips.get(s_id, {}).get(s_if)
                if dst_ip and src_ip:
                    adj_graph[s_id].append((d_id, dst_ip, s_if))
                    adj_graph[d_id].append((s_id, src_ip, d_if))

        # 2. Build Router Profiles
        r_idx = 1
        has_backup = False

        for router in routers:
            r_id = str(router.id)
            r_name = router.hostname or router.name or r_id
            transit_ifs, access_ifs = self.classify_interfaces(router, topology)
            passive_ifs = access_ifs if enable_passive_interfaces else []

            profile = RouterRoutingProfile(
                device_id=r_id,
                device_name=r_name,
                device_model=router.model or "CISCO2911",
                is_multilayer_switch=False,
                protocols=[primary_protocol],
            )

            # --- A. Static & Floating Route Generation ---
            if primary_protocol in (RoutingProtocolType.STATIC, RoutingProtocolType.DEFAULT, RoutingProtocolType.FLOATING_STATIC):
                # Calculate shortest and backup paths to all subnets
                static_routes = self._generate_static_and_floating_routes(
                    source_rid=r_id,
                    routers=routers,
                    adj_graph=adj_graph,
                    dev_subnets=dev_subnets,
                    design=design,
                    enable_floating=enable_floating_backup,
                    floating_distance=floating_distance,
                )
                profile.static_routes = static_routes
                if any(r.is_floating for r in static_routes):
                    has_backup = True

            # --- B. RIPv2 Protocol Generation ---
            elif primary_protocol == RoutingProtocolType.RIP:
                rip_nets = list(dev_subnets.get(r_id, []))
                # Identify if this router possesses a default route / border exit
                has_def = False
                profile.rip_config = RIPConfig(
                    version=2,
                    auto_summary=False,
                    networks=sorted(rip_nets),
                    passive_interfaces=passive_ifs,
                    default_information_originate=has_def,
                )

            # --- C. OSPFv2 Protocol Generation ---
            elif primary_protocol == RoutingProtocolType.OSPF:
                router_id_val = f"{r_idx}.{r_idx}.{r_idx}.{r_idx}"
                ospf_nets: List[OSPFNetworkConfig] = []
                for s in design.subnets:
                    if r_id in s.assigned_interfaces:
                        wildcard = self.calculate_wildcard_mask(s.prefix_length)
                        ospf_nets.append(
                            OSPFNetworkConfig(
                                network=s.network,
                                wildcard_mask=wildcard,
                                area="0",
                            )
                        )

                profile.ospf_config = OSPFConfig(
                    process_id=1,
                    router_id=router_id_val,
                    networks=ospf_nets,
                    passive_interfaces=passive_ifs,
                    default_information_originate=False,
                    reference_bandwidth_mbps=1000,
                )

            # --- D. EIGRP Protocol Generation ---
            elif primary_protocol == RoutingProtocolType.EIGRP:
                eigrp_nets: List[EIGRPNetworkConfig] = []
                for s in design.subnets:
                    if r_id in s.assigned_interfaces:
                        wildcard = self.calculate_wildcard_mask(s.prefix_length)
                        eigrp_nets.append(
                            EIGRPNetworkConfig(
                                network=s.network,
                                wildcard_mask=wildcard,
                            )
                        )

                profile.eigrp_config = EIGRPConfig(
                    as_number=100,
                    auto_summary=False,
                    networks=eigrp_nets,
                    passive_interfaces=passive_ifs,
                    router_id=f"{r_idx}.{r_idx}.{r_idx}.{r_idx}",
                )

            # --- E. Redistributions ---
            if custom_redistributions:
                profile.redistributions = [
                    r for r in custom_redistributions
                    if r.target_protocol.upper() == primary_protocol.value
                ]

            router_profiles[r_id] = profile
            r_idx += 1

        summary = f"Synthesized {primary_protocol.value} routing plan across {len(routers)} routers."
        if has_backup:
            summary += f" Configured redundant floating static routes (Distance: {floating_distance})."

        return RoutingTopologyPlan(
            plan_id=f"rtp-{uuid.uuid4().hex[:8]}",
            project_id=project_id,
            primary_protocol=primary_protocol,
            has_backup_routing=has_backup,
            router_profiles=router_profiles,
            summary_description=summary,
            warnings=warnings,
        )

    def _generate_static_and_floating_routes(
        self,
        source_rid: str,
        routers: List[UNTMDevice],
        adj_graph: Dict[str, List[Tuple[str, str, str]]],
        dev_subnets: Dict[str, Set[str]],
        design: NetworkDesign,
        enable_floating: bool,
        floating_distance: int,
    ) -> List[StaticRouteConfig]:
        """Generate optimal primary static routes and alternate floating static routes using BFS traversal."""
        routes: List[StaticRouteConfig] = []
        subnet_dict = {s.network: s for s in design.subnets}
        local_subnets = dev_subnets.get(source_rid, set())

        # Collect all remote subnets
        all_remote_subnets: Set[str] = set()
        for rid, nets in dev_subnets.items():
            if rid != source_rid:
                all_remote_subnets.update(nets - local_subnets)

        # For each remote subnet, find paths from source_rid to routers owning that subnet
        for target_net in sorted(list(all_remote_subnets)):
            s_obj = subnet_dict.get(target_net)
            netmask = s_obj.netmask if s_obj else "255.255.255.0"

            # Find all target routers hosting this subnet
            target_rids = [
                rid for rid, nets in dev_subnets.items()
                if target_net in nets and rid != source_rid
            ]

            paths = self._find_paths_to_targets(source_rid, target_rids, adj_graph)
            if not paths:
                continue

            # Sort paths by hop length
            paths.sort(key=len)

            # Primary Route (First hop of shortest path)
            primary_path = paths[0]
            if len(primary_path) >= 2:
                primary_next_hop = primary_path[1][1]  # (next_rid, next_hop_ip, local_if)
                routes.append(
                    StaticRouteConfig(
                        destination_network=target_net,
                        netmask=netmask,
                        next_hop=primary_next_hop,
                        administrative_distance=1,
                        is_default=target_net == "0.0.0.0",
                        is_floating=False,
                        description=f"Primary route to {target_net} via {primary_next_hop}",
                    )
                )

                # Floating Static Route (if secondary path exists with a different next hop)
                if enable_floating and len(paths) > 1:
                    for alt_path in paths[1:]:
                        alt_next_hop = alt_path[1][1]
                        if alt_next_hop != primary_next_hop:
                            routes.append(
                                StaticRouteConfig(
                                    destination_network=target_net,
                                    netmask=netmask,
                                    next_hop=alt_next_hop,
                                    administrative_distance=floating_distance,
                                    is_default=target_net == "0.0.0.0",
                                    is_floating=True,
                                    description=f"Floating backup route to {target_net} via {alt_next_hop} (AD {floating_distance})",
                                )
                            )
                            break

        return routes

    def _find_paths_to_targets(
        self,
        src_rid: str,
        target_rids: List[str],
        adj_graph: Dict[str, List[Tuple[str, str, str]]],
    ) -> List[List[Tuple[str, str, str]]]:
        """Find all acyclic paths from src_rid to any of target_rids."""
        paths: List[List[Tuple[str, str, str]]] = []
        target_set = set(target_rids)

        def dfs(curr_rid: str, current_path: List[Tuple[str, str, str]], visited: Set[str]):
            if curr_rid in target_set and len(current_path) > 1:
                paths.append(list(current_path))
                return

            if len(current_path) >= 6:  # limit path depth
                return

            for nxt_rid, nxt_ip, loc_if in adj_graph.get(curr_rid, []):
                if nxt_rid not in visited:
                    visited.add(nxt_rid)
                    current_path.append((nxt_rid, nxt_ip, loc_if))
                    dfs(nxt_rid, current_path, visited)
                    current_path.pop()
                    visited.remove(nxt_rid)

        visited_nodes = {src_rid}
        dfs(src_rid, [(src_rid, "", "")], visited_nodes)
        return paths


routing_engine = RoutingEngine()

