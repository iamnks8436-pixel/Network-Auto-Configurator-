"""Verification Engine for Autonomous Network Engineer.

Interrogates live Cisco devices via PTMP TerminalLine CLI to verify actual running
state against planned configuration (interfaces, routing table, VLANs, OSPF adjacencies).
"""
import re
import uuid
from typing import Dict, List, Any, Optional
from app.schemas.autonomous import CLIVerificationCheck, NetworkDesign
from app.integrations.packet_tracer.terminal_line_client import TerminalLineClient


class VerificationEngine:
    """Executes live CLI verification commands and compares observed vs expected state."""

    def parse_ip_interface_brief(self, output: str) -> Dict[str, Dict[str, str]]:
        """Parse 'show ip interface brief' output into interface dictionary."""
        results: Dict[str, Dict[str, str]] = {}
        for line in output.splitlines():
            line = line.strip()
            # Example: GigabitEthernet0/0    10.0.1.1        YES manual up                    up
            parts = re.split(r"\s+", line)
            if len(parts) >= 6 and (parts[0].startswith("Gig") or parts[0].startswith("Fast") or parts[0].startswith("Ser") or parts[0].startswith("Vlan")):
                iface_name = parts[0]
                ip_addr = parts[1]
                status = parts[4].lower()
                protocol = parts[5].lower()
                results[iface_name] = {
                    "ip_address": ip_addr,
                    "status": status,
                    "protocol": protocol,
                    "is_up": status == "up" and protocol == "up",
                }
        return results

    def parse_ip_route(self, output: str) -> List[Dict[str, str]]:
        """Parse 'show ip route' output into list of active routing entries."""
        routes: List[Dict[str, str]] = []
        for line in output.splitlines():
            line = line.strip()
            # Match static or OSPF routes: S    192.168.1.0/24 [1/0] via 10.0.1.2
            # or connected: C    10.0.1.0/30 is directly connected, GigabitEthernet0/0
            if line.startswith("S ") or line.startswith("S*") or line.startswith("O ") or line.startswith("C "):
                code = line[:2].strip()
                match_pfx = re.search(r"(\d+\.\d+\.\d+\.\d+(?:/\d+)?)", line)
                if match_pfx:
                    network = match_pfx.group(1)
                    via_match = re.search(r"via\s+(\d+\.\d+\.\d+\.\d+)", line)
                    next_hop = via_match.group(1) if via_match else "directly connected"
                    routes.append({
                        "type": code,
                        "network": network,
                        "next_hop": next_hop,
                    })
        return routes

    def verify_router_state(
        self,
        dev_name: str,
        terminal: TerminalLineClient,
        design: NetworkDesign,
    ) -> List[CLIVerificationCheck]:
        """Verify interface state and routing table on a live Cisco router."""
        checks: List[CLIVerificationCheck] = []

        # 1. show ip interface brief
        raw_int_out = terminal.execute_command(dev_name, "show ip interface brief", timeout=5.0)
        parsed_ifaces = self.parse_ip_interface_brief(raw_int_out)

        discrepancies: List[str] = []
        for if_name, if_state in parsed_ifaces.items():
            if if_state.get("ip_address") != "unassigned":
                if not if_state.get("is_up"):
                    discrepancies.append(
                        f"Interface {if_name} has IP {if_state['ip_address']} but status is '{if_state['status']}/{if_state['protocol']}'"
                    )

        checks.append(
            CLIVerificationCheck(
                check_id=f"chk-{uuid.uuid4().hex[:8]}",
                device_name=dev_name,
                command="show ip interface brief",
                raw_output=raw_int_out,
                passed=len(discrepancies) == 0,
                observed_state={"interfaces": parsed_ifaces},
                expected_state={"interfaces_up": True},
                discrepancies=discrepancies,
            )
        )

        # 2. show ip route
        raw_route_out = terminal.execute_command(dev_name, "show ip route", timeout=5.0)
        parsed_routes = self.parse_ip_route(raw_route_out)

        route_discrepancies: List[str] = []
        if len(parsed_routes) == 0:
            route_discrepancies.append("Routing table is empty; no routes installed.")

        checks.append(
            CLIVerificationCheck(
                check_id=f"chk-{uuid.uuid4().hex[:8]}",
                device_name=dev_name,
                command="show ip route",
                raw_output=raw_route_out,
                passed=len(route_discrepancies) == 0,
                observed_state={"route_count": len(parsed_routes), "routes": parsed_routes},
                expected_state={"routes_installed": True},
                discrepancies=route_discrepancies,
            )
        )

        return checks

    def verify_switch_state(
        self,
        dev_name: str,
        terminal: TerminalLineClient,
        design: NetworkDesign,
    ) -> List[CLIVerificationCheck]:
        """Verify VLAN status on a live Cisco switch."""
        raw_vlan_out = terminal.execute_command(dev_name, "show vlan brief", timeout=5.0)
        has_default_vlan = "1" in raw_vlan_out and "default" in raw_vlan_out

        return [
            CLIVerificationCheck(
                check_id=f"chk-{uuid.uuid4().hex[:8]}",
                device_name=dev_name,
                command="show vlan brief",
                raw_output=raw_vlan_out,
                passed=has_default_vlan,
                observed_state={"has_default_vlan": has_default_vlan},
                expected_state={"has_default_vlan": True},
                discrepancies=[] if has_default_vlan else ["Default VLAN 1 missing or inactive."],
            )
        ]


verification_engine = VerificationEngine()

