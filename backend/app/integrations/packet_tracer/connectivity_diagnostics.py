"""Network diagnostics and root-cause analyzer using live Packet Tracer evidence."""
from typing import Dict, List, Any, Optional, Tuple
from app.core.logging import logger
from app.schemas.packet_tracer import (
    ConnectivityTestItem,
    DeviceDiagnosticInfo,
)


class ConnectivityDiagnosticsEngine:
    """Diagnoses network failures using live evidence collected from Packet Tracer."""

    @staticmethod
    def diagnose_test_failure(
        test: ConnectivityTestItem,
        source_diag: Optional[DeviceDiagnosticInfo],
        target_diag: Optional[DeviceDiagnosticInfo],
        router_diags: Dict[str, DeviceDiagnosticInfo],
    ) -> Tuple[Optional[str], List[str], List[str]]:
        """Determine likely root causes and remediation suggestions for a failed connectivity test.

        Returns:
            (primary_diagnostic: str, potential_causes: List[str], suggestions: List[str])
        """
        causes: List[str] = []
        suggestions: List[str] = []

        src_name = test.source_device_name
        dst_name = test.target_device_name
        dst_ip = test.target_ip

        # 1. Check Source Gateway Configuration
        if source_diag and source_diag.default_gateway:
            # If testing gateway itself and failed
            if test.category == "default_gateway":
                causes.append(f"Source host '{src_name}' cannot reach its default gateway {dst_ip}.")
                suggestions.append(f"Verify that gateway IP {dst_ip} is configured on the connected router interface and the interface is operational ('no shutdown').")

        # 2. Check Interface Operational Statuses
        if source_diag and source_diag.interfaces_down:
            down_ifcs = ", ".join(source_diag.interfaces_down)
            causes.append(f"Source device '{src_name}' has down interfaces: {down_ifcs}.")
            suggestions.append(f"Issue 'no shutdown' on interface(s) {down_ifcs} on '{src_name}'.")

        if target_diag and target_diag.interfaces_down:
            down_ifcs = ", ".join(target_diag.interfaces_down)
            causes.append(f"Target device '{dst_name}' has down interfaces: {down_ifcs}.")
            suggestions.append(f"Issue 'no shutdown' on interface(s) {down_ifcs} on '{dst_name}'.")

        # 3. Check Routing Table on Intermediate Routers
        if test.category in ("inter_subnet", "server_reachability"):
            dst_prefix = ".".join(dst_ip.split(".")[:3]) + ".0"
            src_ip = test.source_ip
            src_prefix = ".".join(src_ip.split(".")[:3]) + ".0"

            missing_forward_route = []
            missing_return_route = []

            for r_name, r_diag in router_diags.items():
                routes = r_diag.static_routes
                has_forward = any(rt.get("network") == dst_prefix for rt in routes)
                has_return = any(rt.get("network") == src_prefix for rt in routes)

                # Check if router needs this route (i.e. not directly connected)
                is_direct_dst = any(dst_prefix in ip for ip in r_diag.ip_addresses)
                is_direct_src = any(src_prefix in ip for ip in r_diag.ip_addresses)

                if not is_direct_dst and not has_forward:
                    missing_forward_route.append(r_name)
                if not is_direct_src and not has_return:
                    missing_return_route.append(r_name)

            if missing_forward_route:
                r_list = ", ".join(missing_forward_route)
                causes.append(f"Missing forward route to subnet {dst_prefix}/24 on router(s): {r_list}.")
                suggestions.append(f"Configure static route 'ip route {dst_prefix} 255.255.255.0 <next-hop>' on {r_list}.")

            if missing_return_route:
                r_list = ", ".join(missing_return_route)
                causes.append(f"Missing return route to source subnet {src_prefix}/24 on router(s): {r_list}.")
                suggestions.append(f"Configure return static route 'ip route {src_prefix} 255.255.255.0 <next-hop>' on {r_list}.")

        # 4. Check ARP Resolution
        if source_diag and source_diag.arp_entries:
            has_arp = any(entry.get("address") == dst_ip for entry in source_diag.arp_entries)
            if not has_arp and test.category in ("local_subnet", "default_gateway"):
                causes.append(f"No ARP resolution for target IP {dst_ip} on '{src_name}'.")
                suggestions.append(f"Check physical layer connection and verify VLAN port assignments between '{src_name}' and '{dst_name}'.")

        # 5. Fallback Default Diagnosis
        if not causes:
            if test.status == "timeout":
                causes.append("ICMP Echo Requests timed out with 100% packet loss.")
                suggestions.append("Verify end-to-end IP addressing, router forwarding, and link layer connectivity.")
            else:
                causes.append("Destination host unreachable or packet loss exceeded acceptable threshold.")
                suggestions.append("Inspect cable connections and router forwarding tables.")

        primary = causes[0] if causes else "Connectivity test failed."
        return primary, causes, suggestions

