"""IPv4 validation, subnetting, and automated addressing plan generation for Packet Tracer."""
import ipaddress
from typing import Dict, List, Tuple, Set, Optional, Any
from app.core.logging import logger


def validate_ipv4(ip_str: str) -> bool:
    """Check if string is a valid IPv4 address."""
    if not ip_str or not isinstance(ip_str, str):
        return False
    try:
        ip = ipaddress.IPv4Address(ip_str.strip())
        return not ip.is_loopback and not ip.is_multicast and not ip.is_unspecified
    except ValueError:
        return False


def validate_subnet_mask(mask_str: str) -> bool:
    """Validate whether string is a contiguous IPv4 subnet mask (e.g. 255.255.255.0)."""
    if not mask_str or not isinstance(mask_str, str):
        return False
    try:
        net = ipaddress.IPv4Network(f"0.0.0.0/{mask_str.strip()}", strict=False)
        return True
    except ValueError:
        return False


def cidr_to_netmask(prefix_len: int) -> str:
    """Convert prefix length (e.g. 24) to dotted decimal subnet mask (255.255.255.0)."""
    if prefix_len < 0 or prefix_len > 32:
        prefix_len = 24
    return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix_len}").netmask)


def netmask_to_cidr(netmask_str: str) -> int:
    """Convert dotted decimal subnet mask to prefix length (e.g. 255.255.255.0 -> 24)."""
    try:
        net = ipaddress.IPv4Network(f"0.0.0.0/{netmask_str.strip()}", strict=False)
        return net.prefixlen
    except Exception:
        return 24


def get_network_address(ip_str: str, mask_str: str) -> str:
    """Return the network ID for an IP and subnet mask."""
    try:
        net = ipaddress.IPv4Network(f"{ip_str.strip()}/{mask_str.strip()}", strict=False)
        return str(net.network_address)
    except Exception:
        return ""


def get_broadcast_address(ip_str: str, mask_str: str) -> str:
    """Return the broadcast address for an IP and subnet mask."""
    try:
        net = ipaddress.IPv4Network(f"{ip_str.strip()}/{mask_str.strip()}", strict=False)
        return str(net.broadcast_address)
    except Exception:
        return ""


def is_network_or_broadcast(ip_str: str, mask_str: str) -> bool:
    """Check if an IP address is the network identifier or broadcast address of its subnet."""
    try:
        ip = ipaddress.IPv4Address(ip_str.strip())
        net = ipaddress.IPv4Network(f"{ip_str.strip()}/{mask_str.strip()}", strict=False)
        return ip == net.network_address or ip == net.broadcast_address
    except Exception:
        return False


def subnets_overlap(net1_str: str, mask1_str: str, net2_str: str, mask2_str: str) -> bool:
    """Check if two IPv4 subnets overlap with each other."""
    try:
        net1 = ipaddress.IPv4Network(f"{net1_str.strip()}/{mask1_str.strip()}", strict=False)
        net2 = ipaddress.IPv4Network(f"{net2_str.strip()}/{mask2_str.strip()}", strict=False)
        return net1.overlaps(net2)
    except Exception:
        return False


def generate_topology_addressing_plan(
    devices: List[Dict[str, Any]],
    connections: List[Dict[str, Any]],
    link_mappings: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """Generate a clean, conflict-free addressing plan for a topology lacking pre-assigned IPs.

    Finds Layer 2 connected segments (transitive closure across switches) and router-to-router
    point-to-point links, assigning structured, predictable subnets:
      - Point-to-point router links: 10.0.X.0/24 (e.g. 10.0.12.0/24 for R1-R2)
      - End-user / server LAN segments: 192.168.Y.0/24 (e.g. 192.168.1.0/24, 192.168.20.0/24)
      - Gateway assignment: .1 for default gateway router
      - Switch management: .2 on management VLAN (VLAN 1)
      - Host assignment: .10, .11, ... for PCs and Servers

    Returns:
        (addressing_plan: Dict[device_id, Dict[interface_name, InterfacePlan]], warnings: List[str])
    """
    warnings: List[str] = []
    device_lookup = {str(d.get("id")): d for d in devices}

    # Step 1: Build adjacency graph across Layer 2 switches to find L2 broadcast domains
    # Non-switch devices are router, server, pc_host
    adj: Dict[str, List[Tuple[str, str, str]]] = {dev_id: [] for dev_id in device_lookup}

    for conn in connections:
        src_id = str(conn.get("source_device_id"))
        dst_id = str(conn.get("destination_device_id") or conn.get("target_device_id"))
        src_if = conn.get("source_interface") or "eth0"
        dst_if = conn.get("destination_interface") or conn.get("target_interface") or "eth0"

        if src_id in adj and dst_id in adj:
            adj[src_id].append((dst_id, src_if, dst_if))
            adj[dst_id].append((src_id, dst_if, src_if))

    # Identify router interfaces and host interfaces
    # A segment is formed by either:
    # A) Router interface <-> Router interface (P2P link)
    # B) Router interface <-> [Switches] <-> Hosts (LAN segment)
    # C) Switch <-> Switch mesh

    # Find connected components through switches only
    visited_switches: Set[str] = set()
    segments: List[Dict[str, Any]] = []

    # First, traverse from each router interface to see what L2 domain it connects to
    for dev_id, dev in device_lookup.items():
        role = str(dev.get("device_role", "")).lower()
        if "router" not in role:
            continue

        for neighbor_id, local_if, remote_if in adj.get(dev_id, []):
            neighbor = device_lookup.get(neighbor_id)
            if not neighbor:
                continue
            neighbor_role = str(neighbor.get("device_role", "")).lower()

            if "router" in neighbor_role:
                # Direct Router-to-Router P2P link (prevent adding twice)
                if dev_id < neighbor_id:
                    segments.append({
                        "type": "p2p_router",
                        "router1": (dev_id, local_if),
                        "router2": (neighbor_id, remote_if),
                        "endpoints": [(dev_id, local_if), (neighbor_id, remote_if)],
                    })
            elif "switch" in neighbor_role:
                # LAN segment through a switch: flood BFS across switches to collect all endpoints
                lan_endpoints = [(dev_id, local_if)]
                sw_queue = [neighbor_id]
                visited_in_lan = {neighbor_id}

                while sw_queue:
                    curr_sw = sw_queue.pop(0)
                    for next_id, sw_local_if, next_remote_if in adj.get(curr_sw, []):
                        next_dev = device_lookup.get(next_id)
                        if not next_dev:
                            continue
                        next_role = str(next_dev.get("device_role", "")).lower()

                        if "switch" in next_role and next_id not in visited_in_lan:
                            visited_in_lan.add(next_id)
                            sw_queue.append(next_id)
                        elif "router" in next_role and (next_id, next_remote_if) != (dev_id, local_if):
                            lan_endpoints.append((next_id, next_remote_if))
                        elif ("host" in next_role or "server" in next_role or "pc" in next_role):
                            lan_endpoints.append((next_id, next_remote_if))

                # Check if this segment was already registered
                endpoint_set = set(lan_endpoints)
                existing = False
                for seg in segments:
                    if set(seg.get("endpoints", [])) == endpoint_set:
                        existing = True
                        break
                if not existing:
                    segments.append({
                        "type": "lan_segment",
                        "gateway": (dev_id, local_if),
                        "switches": list(visited_in_lan),
                        "endpoints": lan_endpoints,
                    })
            elif "host" in neighbor_role or "server" in neighbor_role or "pc" in neighbor_role:
                # Direct Router-to-Host link
                segments.append({
                    "type": "lan_segment",
                    "gateway": (dev_id, local_if),
                    "switches": [],
                    "endpoints": [(dev_id, local_if), (neighbor_id, remote_if)],
                })

    # Subnet Allocators
    lan_index = 1
    p2p_index = 12

    addressing_plan: Dict[str, Dict[str, Any]] = {dev_id: {} for dev_id in device_lookup}

    for seg in segments:
        if seg["type"] == "p2p_router":
            r1_id, r1_if = seg["router1"]
            r2_id, r2_if = seg["router2"]
            r1_host = device_lookup[r1_id].get("hostname", r1_id)
            r2_host = device_lookup[r2_id].get("hostname", r2_id)

            # Subnet e.g. 10.0.12.0/24
            subnet_prefix = f"10.0.{p2p_index}"
            p2p_index += 11
            mask = "255.255.255.0"

            ip1 = f"{subnet_prefix}.1"
            ip2 = f"{subnet_prefix}.2"

            addressing_plan[r1_id][r1_if] = {
                "ip_address": ip1,
                "subnet_mask": mask,
                "prefix_len": 24,
                "default_gateway": None,
                "segment_name": f"P2P Link {r1_host}-{r2_host}",
                "network": f"{subnet_prefix}.0",
            }
            addressing_plan[r2_id][r2_if] = {
                "ip_address": ip2,
                "subnet_mask": mask,
                "prefix_len": 24,
                "default_gateway": None,
                "segment_name": f"P2P Link {r1_host}-{r2_host}",
                "network": f"{subnet_prefix}.0",
            }

        elif seg["type"] == "lan_segment":
            gw_dev_id, gw_if = seg["gateway"]
            gw_host = device_lookup[gw_dev_id].get("hostname", gw_dev_id)

            # Subnet e.g. 192.168.1.0/24 or 192.168.20.0/24
            subnet_num = lan_index if lan_index == 1 else lan_index * 10
            lan_index += 1
            subnet_prefix = f"192.168.{subnet_num}"
            mask = "255.255.255.0"
            gw_ip = f"{subnet_prefix}.1"

            # Assign gateway
            addressing_plan[gw_dev_id][gw_if] = {
                "ip_address": gw_ip,
                "subnet_mask": mask,
                "prefix_len": 24,
                "default_gateway": None,
                "segment_name": f"LAN {subnet_prefix}.0/24 (via {gw_host})",
                "network": f"{subnet_prefix}.0",
            }

            # Assign switches in this LAN management IP (.2, .3, ...)
            sw_host_index = 2
            for sw_id in seg.get("switches", []):
                sw_ip = f"{subnet_prefix}.{sw_host_index}"
                sw_host_index += 1
                addressing_plan[sw_id]["Vlan1"] = {
                    "ip_address": sw_ip,
                    "subnet_mask": mask,
                    "prefix_len": 24,
                    "default_gateway": gw_ip,
                    "segment_name": f"LAN Management {subnet_prefix}.0/24",
                    "network": f"{subnet_prefix}.0",
                }

            # Assign end hosts (.10, .11, ...)
            host_index = 10
            for end_id, end_if in seg["endpoints"]:
                if end_id == gw_dev_id:
                    continue
                end_dev = device_lookup.get(end_id)
                if not end_dev:
                    continue
                end_role = str(end_dev.get("device_role", "")).lower()
                if "host" in end_role or "server" in end_role or "pc" in end_role:
                    h_ip = f"{subnet_prefix}.{host_index}"
                    host_index += 1
                    addressing_plan[end_id][end_if] = {
                        "ip_address": h_ip,
                        "subnet_mask": mask,
                        "prefix_len": 24,
                        "default_gateway": gw_ip,
                        "segment_name": f"LAN {subnet_prefix}.0/24",
                        "network": f"{subnet_prefix}.0",
                    }

    warnings.append("No IP addresses were specified in source UNTM topology; generated standard hierarchical addressing plan.")
    return addressing_plan, warnings
