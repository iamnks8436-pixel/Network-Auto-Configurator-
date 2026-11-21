"""Routing Verification Engine for Cisco Packet Tracer.

Executes and deeply parses live Cisco IOS routing commands:
- 'show ip route' (Static, RIP, OSPF, EIGRP, Connected, Default)
- 'show ip protocols' (Active protocols, network statements, passive interfaces)
- 'show ip ospf neighbor' (Adjacency state, DR/BDR roles, dead timers)
- 'show ip eigrp neighbors' (Peer IP, hold times, interfaces)
"""
import re
import uuid
from typing import Dict, List, Any, Optional
from app.core.logging import logger
from app.schemas.routing import (
    RouteTableEntry,
    OSPFNeighborState,
    EIGRPNeighborState,
    RoutingOperationalState,
)
from app.integrations.packet_tracer.terminal_line_client import TerminalLineClient


class RoutingVerificationEngine:
    """Interrogates live Cisco IOS routers to extract and structure operational routing state."""

    @staticmethod
    def parse_routing_table(raw_output: str) -> List[RouteTableEntry]:
        """Parse 'show ip route' output into structured RouteTableEntry records."""
        entries: List[RouteTableEntry] = []
        lines = raw_output.splitlines()

        for line in lines:
            trimmed = line.strip()
            if not trimmed or trimmed.startswith("Codes:") or trimmed.startswith("Gateway of last resort"):
                continue

            # Check candidate default route indicator
            is_default = trimmed.startswith("S*") or "0.0.0.0/0" in trimmed

            # Determine code and protocol name
            code = ""
            proto = "Unknown"
            if trimmed.startswith("S*"):
                code = "S*"
                proto = "Default Static"
            elif trimmed.startswith("S "):
                code = "S"
                proto = "Static"
            elif trimmed.startswith("R "):
                code = "R"
                proto = "RIP"
            elif trimmed.startswith("O IA"):
                code = "O IA"
                proto = "OSPF Inter-Area"
            elif trimmed.startswith("O E1") or trimmed.startswith("O E2"):
                code = trimmed[:4]
                proto = "OSPF External"
            elif trimmed.startswith("O "):
                code = "O"
                proto = "OSPF"
            elif trimmed.startswith("D EX"):
                code = "D EX"
                proto = "EIGRP External"
            elif trimmed.startswith("D "):
                code = "D"
                proto = "EIGRP"
            elif trimmed.startswith("C "):
                code = "C"
                proto = "Connected"
            elif trimmed.startswith("L "):
                code = "L"
                proto = "Local"
            else:
                continue

            # Extract prefix (e.g. 192.168.1.0/24 or 0.0.0.0/0)
            prefix_match = re.search(r"(\d+\.\d+\.\d+\.\d+(?:/\d+)?)", trimmed)
            if not prefix_match:
                continue
            prefix = prefix_match.group(1)

            # Extract AD / Metric: [110/2] or [1/0] or [120/1]
            ad = None
            metric = None
            bracket_match = re.search(r"\[(\d+)/(\d+)\]", trimmed)
            if bracket_match:
                ad = int(bracket_match.group(1))
                metric = int(bracket_match.group(2))
            elif code == "C" or code == "L":
                ad = 0
                metric = 0
            elif code == "S":
                ad = 1
                metric = 0

            # Extract next-hop IP or interface
            next_hop = "directly connected"
            via_match = re.search(r"via\s+(\d+\.\d+\.\d+\.\d+)", trimmed)
            if via_match:
                next_hop = via_match.group(1)

            # Extract egress interface (e.g. GigabitEthernet0/0)
            iface = None
            iface_match = re.search(r"(GigabitEthernet\S+|FastEthernet\S+|Ethernet\S+|Serial\S+|Vlan\S+)", trimmed)
            if iface_match:
                iface = iface_match.group(1).rstrip(",")

            entries.append(
                RouteTableEntry(
                    protocol_code=code,
                    protocol_name=proto,
                    prefix=prefix,
                    administrative_distance=ad,
                    metric=metric,
                    next_hop=next_hop,
                    interface=iface,
                    is_candidate_default=is_default,
                )
            )

        return entries

    @staticmethod
    def parse_ip_protocols(raw_output: str) -> Dict[str, Any]:
        """Parse 'show ip protocols' output into active protocols, networks, and passive interfaces."""
        active_protocols: List[str] = []
        networks: List[str] = []
        passive_interfaces: List[str] = []

        lines = raw_output.splitlines()
        in_networks = False
        in_passive = False

        for line in lines:
            stripped = line.strip()
            # Routing Protocol is "rip" or "ospf 1" or "eigrp 100"
            proto_match = re.search(r'Routing Protocol is "(.*?)"', stripped, re.IGNORECASE)
            if proto_match:
                active_protocols.append(proto_match.group(1))

            if "Routing for Networks:" in stripped:
                in_networks = True
                in_passive = False
                continue
            elif "Passive Interface(s):" in stripped:
                in_passive = True
                in_networks = False
                continue
            elif stripped.startswith("Routing Information Sources:") or stripped.startswith("Distance:"):
                in_networks = False
                in_passive = False

            if in_networks and stripped:
                # e.g. "10.0.0.0" or "192.168.1.0/24"
                for net_item in stripped.split():
                    if re.match(r"^\d+\.\d+\.\d+\.\d+", net_item):
                        networks.append(net_item)

            if in_passive and stripped:
                for if_item in stripped.split():
                    if if_item.startswith("Gig") or if_item.startswith("Fast") or if_item.startswith("Eth") or if_item.startswith("Ser"):
                        passive_interfaces.append(if_item)

        return {
            "active_protocols": active_protocols,
            "networks": sorted(list(set(networks))),
            "passive_interfaces": sorted(list(set(passive_interfaces))),
        }

    @staticmethod
    def parse_ospf_neighbors(raw_output: str) -> List[OSPFNeighborState]:
        """Parse 'show ip ospf neighbor' output into OSPFNeighborState records."""
        neighbors: List[OSPFNeighborState] = []
        lines = raw_output.splitlines()

        for line in lines:
            trimmed = line.strip()
            # Example: 2.2.2.2  1   FULL/BDR    00:00:32    10.0.12.2   GigabitEthernet0/1
            parts = re.split(r"\s+", trimmed)
            if len(parts) >= 6 and re.match(r"^\d+\.\d+\.\d+\.\d+$", parts[0]):
                nbr_id = parts[0]
                priority = int(parts[1]) if parts[1].isdigit() else 1
                state = parts[2]
                dead_time = parts[3]
                address = parts[4]
                iface = parts[5]

                neighbors.append(
                    OSPFNeighborState(
                        neighbor_id=nbr_id,
                        priority=priority,
                        state=state,
                        dead_time=dead_time,
                        address=address,
                        interface=iface,
                    )
                )

        return neighbors

    @staticmethod
    def parse_eigrp_neighbors(raw_output: str) -> List[EIGRPNeighborState]:
        """Parse 'show ip eigrp neighbors' output."""
        neighbors: List[EIGRPNeighborState] = []
        lines = raw_output.splitlines()

        for line in lines:
            trimmed = line.strip()
            # Example: 0   10.0.12.2   Gi0/1   12  00:04:15    1   40  0
            parts = re.split(r"\s+", trimmed)
            if len(parts) >= 7 and parts[0].isdigit() and re.match(r"^\d+\.\d+\.\d+\.\d+$", parts[1]):
                nbr_ip = parts[1]
                iface = parts[2]
                hold = int(parts[3]) if parts[3].isdigit() else 15
                uptime = parts[4]
                srtt = int(parts[5]) if parts[5].isdigit() else 1

                neighbors.append(
                    EIGRPNeighborState(
                        neighbor_ip=nbr_ip,
                        interface=iface,
                        hold_time=hold,
                        uptime=uptime,
                        srtt_ms=srtt,
                    )
                )

        return neighbors

    def inspect_device_routing(
        self,
        device_name: str,
        terminal: TerminalLineClient,
        expected_protocol: str = "STATIC",
        expected_subnets: Optional[List[str]] = None,
    ) -> RoutingOperationalState:
        """Query live Cisco IOS router via TerminalLine and construct RoutingOperationalState."""
        # 1. show ip route
        raw_route = terminal.execute_command(device_name, "show ip route", timeout=5.0)
        routes = self.parse_routing_table(raw_route)

        # 2. show ip protocols
        raw_proto = terminal.execute_command(device_name, "show ip protocols", timeout=5.0)
        proto_data = self.parse_ip_protocols(raw_proto)

        # 3. show ip ospf neighbor (if OSPF)
        ospf_neighbors: List[OSPFNeighborState] = []
        if expected_protocol == "OSPF" or any("ospf" in p.lower() for p in proto_data["active_protocols"]):
            raw_ospf = terminal.execute_command(device_name, "show ip ospf neighbor", timeout=5.0)
            ospf_neighbors = self.parse_ospf_neighbors(raw_ospf)

        # 4. show ip eigrp neighbors (if EIGRP)
        eigrp_neighbors: List[EIGRPNeighborState] = []
        if expected_protocol == "EIGRP" or any("eigrp" in p.lower() for p in proto_data["active_protocols"]):
            raw_eigrp = terminal.execute_command(device_name, "show ip eigrp neighbors", timeout=5.0)
            eigrp_neighbors = self.parse_eigrp_neighbors(raw_eigrp)

        # Evaluate convergence and discrepancies
        discrepancies: List[str] = []
        installed_prefixes = {r.prefix for r in routes}

        if expected_subnets:
            for s_net in expected_subnets:
                # Check exact or supernet match
                net_found = any(s_net in pfx or pfx in s_net for pfx in installed_prefixes)
                if not net_found:
                    discrepancies.append(f"Subnet {s_net} missing from routing table on {device_name}.")

        if expected_protocol == "OSPF":
            if not ospf_neighbors:
                discrepancies.append(f"No active OSPF neighbors detected on {device_name}.")
            else:
                for nbr in ospf_neighbors:
                    if "FULL" not in nbr.state and "2WAY" not in nbr.state:
                        discrepancies.append(f"OSPF neighbor {nbr.neighbor_id} on {nbr.interface} is in non-converged state '{nbr.state}'.")

        is_converged = len(discrepancies) == 0 and len(routes) > 0

        return RoutingOperationalState(
            device_name=device_name,
            is_router=True,
            installed_routes=routes,
            active_protocols=proto_data["active_protocols"],
            passive_interfaces=proto_data["passive_interfaces"],
            ospf_neighbors=ospf_neighbors,
            eigrp_neighbors=eigrp_neighbors,
            is_converged=is_converged,
            discrepancies=discrepancies,
        )


routing_verification_engine = RoutingVerificationEngine()

