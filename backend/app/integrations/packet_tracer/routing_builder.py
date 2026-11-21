"""Static route calculation and resolution engine for multi-router topologies."""
import ipaddress
from typing import Dict, List, Tuple, Set, Any, Optional
from app.core.logging import logger


class RoutingBuilder:
    """Calculates minimal, loop-free static routes across all routers in the topology."""

    @staticmethod
    def calculate_static_routes(
        routers: List[Dict[str, Any]],
        addressing_plan: Dict[str, Dict[str, Any]],
        connections: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, str]]]:
        """Generate static routes for all routers to reach remote subnets.

        Returns:
            Dict[device_id, List[{"network": str, "subnet_mask": str, "next_hop": str, "description": str}]]
        """
        router_ids = {str(r.get("id")) for r in routers}
        routes_by_router: Dict[str, List[Dict[str, str]]] = {rid: [] for rid in router_ids}

        # 1. Map directly connected subnets per router
        direct_subnets: Dict[str, Set[str]] = {rid: set() for rid in router_ids}
        # Map (router_id, neighbor_router_id) -> neighbor_ip
        p2p_next_hops: Dict[Tuple[str, str], str] = {}

        # Collect all networks in the topology
        all_networks: Dict[str, str] = {}  # network_str -> subnet_mask

        for rid in router_ids:
            for if_name, if_plan in addressing_plan.get(rid, {}).items():
                net = if_plan.get("network")
                mask = if_plan.get("subnet_mask", "255.255.255.0")
                if net:
                    direct_subnets[rid].add(net)
                    all_networks[net] = mask

        # Also collect LAN networks attached to switches
        for dev_id, if_map in addressing_plan.items():
            for if_name, if_plan in if_map.items():
                net = if_plan.get("network")
                mask = if_plan.get("subnet_mask", "255.255.255.0")
                if net:
                    all_networks[net] = mask

        # 2. Build router-to-router adjacency graph
        router_adj: Dict[str, List[Tuple[str, str]]] = {rid: [] for rid in router_ids}

        for conn in connections:
            src_id = str(conn.get("source_device_id"))
            dst_id = str(conn.get("destination_device_id") or conn.get("target_device_id"))
            src_if = conn.get("source_interface")
            dst_if = conn.get("destination_interface") or conn.get("target_interface")

            if src_id in router_ids and dst_id in router_ids:
                src_ip_info = addressing_plan.get(src_id, {}).get(src_if, {})
                dst_ip_info = addressing_plan.get(dst_id, {}).get(dst_if, {})

                src_ip = src_ip_info.get("ip_address")
                dst_ip = dst_ip_info.get("ip_address")

                if src_ip and dst_ip:
                    # Next-hop from src to dst is dst_ip
                    router_adj[src_id].append((dst_id, dst_ip))
                    router_adj[dst_id].append((src_id, src_ip))
                    p2p_next_hops[(src_id, dst_id)] = dst_ip
                    p2p_next_hops[(dst_id, src_id)] = src_ip

        # 3. For each router, find shortest path (BFS) to every other router
        for src_rid in router_ids:
            # BFS to find next-hop towards all reachable routers
            first_hop: Dict[str, str] = {}  # target_router_id -> next_hop_ip_on_src
            queue: List[str] = []
            visited = {src_rid}

            # Immediate neighbors
            for nbr_id, nbr_ip in router_adj.get(src_rid, []):
                first_hop[nbr_id] = nbr_ip
                visited.add(nbr_id)
                queue.append(nbr_id)

            while queue:
                curr_id = queue.pop(0)
                hop_ip = first_hop.get(curr_id)
                if not hop_ip:
                    continue
                for next_id, _ in router_adj.get(curr_id, []):
                    if next_id not in visited:
                        visited.add(next_id)
                        first_hop[next_id] = hop_ip
                        queue.append(next_id)

            # For each target router, route to its directly connected LANs/subnets
            for tgt_rid, hop_ip in first_hop.items():
                for tgt_net in direct_subnets.get(tgt_rid, []):
                    # Only add route if not directly connected to src_rid
                    if tgt_net not in direct_subnets[src_rid]:
                        mask = all_networks.get(tgt_net, "255.255.255.0")
                        # Check duplicate
                        if not any(r["network"] == tgt_net for r in routes_by_router[src_rid]):
                            routes_by_router[src_rid].append({
                                "network": tgt_net,
                                "subnet_mask": mask,
                                "next_hop": hop_ip,
                                "description": f"Route to {tgt_net}/{mask} via {hop_ip}",
                            })

        return routes_by_router
