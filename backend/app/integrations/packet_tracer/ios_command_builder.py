"""Cisco IOS configuration command generator for routers and Catalyst switches."""
from typing import List, Dict, Any, Optional


class IOSCommandBuilder:
    """Generates clean, standardized Cisco IOS commands."""

    @staticmethod
    def build_router_interface_commands(
        port_name: str,
        ip_address: str,
        subnet_mask: str,
        description: Optional[str] = None,
        no_shutdown: bool = True,
    ) -> List[str]:
        """Generate commands to configure an IPv4 address on a router interface."""
        cmds = [f"interface {port_name}"]
        if description:
            cmds.append(f"description {description}")
        cmds.append(f"ip address {ip_address} {subnet_mask}")
        if no_shutdown:
            cmds.append("no shutdown")
        cmds.append("exit")
        return cmds

    @staticmethod
    def build_switch_vlan_commands(vlan_id: int, vlan_name: Optional[str] = None) -> List[str]:
        """Generate commands to create and name a VLAN on a Catalyst switch."""
        cmds = [f"vlan {vlan_id}"]
        if vlan_name:
            # Cisco VLAN names cannot contain spaces
            safe_name = vlan_name.replace(" ", "_")[:32]
            cmds.append(f"name {safe_name}")
        cmds.append("exit")
        return cmds

    @staticmethod
    def build_switch_access_port_commands(
        port_name: str,
        vlan_id: int = 1,
        no_shutdown: bool = True,
    ) -> List[str]:
        """Generate commands to configure a switchport in access mode."""
        cmds = [
            f"interface {port_name}",
            "switchport mode access",
        ]
        if vlan_id > 1:
            cmds.append(f"switchport access vlan {vlan_id}")
        if no_shutdown:
            cmds.append("no shutdown")
        cmds.append("exit")
        return cmds

    @staticmethod
    def build_switch_trunk_port_commands(
        port_name: str,
        native_vlan: Optional[int] = None,
        no_shutdown: bool = True,
    ) -> List[str]:
        """Generate commands to configure a switchport in trunk mode."""
        cmds = [
            f"interface {port_name}",
            "switchport mode trunk",
        ]
        if native_vlan and native_vlan > 1:
            cmds.append(f"switchport trunk native vlan {native_vlan}")
        if no_shutdown:
            cmds.append("no shutdown")
        cmds.append("exit")
        return cmds

    @staticmethod
    def build_switch_management_commands(
        vlan_id: int = 1,
        ip_address: Optional[str] = None,
        subnet_mask: Optional[str] = None,
        default_gateway: Optional[str] = None,
    ) -> List[str]:
        """Generate commands to configure switch management SVI and default gateway."""
        cmds: List[str] = []
        if ip_address and subnet_mask:
            cmds.extend([
                f"interface Vlan{vlan_id}",
                f"ip address {ip_address} {subnet_mask}",
                "no shutdown",
                "exit",
            ])
        if default_gateway:
            cmds.append(f"ip default-gateway {default_gateway}")
        return cmds

    @staticmethod
    def build_static_route_commands(routes: List[Dict[str, Any]]) -> List[str]:
        """Generate static route statements: ip route <network> <mask|prefix> <next-hop|exit-interface> [distance] [name <name>]."""
        cmds = []
        for r in routes:
            net = r.get("network") or r.get("destination_network")
            mask = r.get("subnet_mask") or r.get("netmask")
            next_hop = r.get("next_hop")
            exit_if = r.get("exit_interface")
            distance = r.get("administrative_distance") or r.get("distance")
            name = r.get("name")
            permanent = r.get("permanent", False)

            if not net or not mask:
                continue

            target = ""
            if exit_if and next_hop:
                target = f"{exit_if} {next_hop}"
            elif next_hop:
                target = str(next_hop)
            elif exit_if:
                target = str(exit_if)

            if not target:
                continue

            cmd_parts = [f"ip route {net} {mask} {target}"]
            if distance and int(distance) > 1:
                cmd_parts.append(str(int(distance)))
            if name:
                safe_name = str(name).replace(" ", "_")[:32]
                cmd_parts.append(f"name {safe_name}")
            if permanent:
                cmd_parts.append("permanent")

            cmds.append(" ".join(cmd_parts))
        return cmds

    @staticmethod
    def build_rip_commands(
        version: int = 2,
        auto_summary: bool = False,
        networks: Optional[List[str]] = None,
        passive_interfaces: Optional[List[str]] = None,
        default_information_originate: bool = False,
    ) -> List[str]:
        """Generate Cisco IOS commands to configure RIP routing process."""
        cmds = ["router rip"]
        if version == 2:
            cmds.append("version 2")
        if not auto_summary:
            cmds.append("no auto-summary")

        for net in (networks or []):
            cmds.append(f"network {net}")

        for p_if in (passive_interfaces or []):
            cmds.append(f"passive-interface {p_if}")

        if default_information_originate:
            cmds.append("default-information originate")

        cmds.append("exit")
        return cmds

    @staticmethod
    def build_ospf_commands(
        process_id: int = 1,
        router_id: Optional[str] = None,
        networks: Optional[List[Dict[str, str]]] = None,
        passive_interfaces: Optional[List[str]] = None,
        default_information_originate: bool = False,
        default_originate_always: bool = False,
        reference_bandwidth_mbps: Optional[int] = None,
        interface_costs: Optional[Dict[str, int]] = None,
    ) -> List[str]:
        """Generate Cisco IOS commands to configure OSPFv2 routing process."""
        cmds = [f"router ospf {process_id}"]
        if router_id:
            cmds.append(f"router-id {router_id}")

        for n in (networks or []):
            net = n.get("network")
            wildcard = n.get("wildcard") or n.get("wildcard_mask", "0.0.0.255")
            area = n.get("area", "0")
            if net:
                cmds.append(f"network {net} {wildcard} area {area}")

        for p_if in (passive_interfaces or []):
            cmds.append(f"passive-interface {p_if}")

        if default_information_originate:
            originate_cmd = "default-information originate"
            if default_originate_always:
                originate_cmd += " always"
            cmds.append(originate_cmd)

        if reference_bandwidth_mbps:
            cmds.append(f"auto-cost reference-bandwidth {reference_bandwidth_mbps}")

        cmds.append("exit")

        # Custom interface costs
        for if_name, cost in (interface_costs or {}).items():
            cmds.extend([
                f"interface {if_name}",
                f"ip ospf cost {cost}",
                "exit",
            ])

        return cmds

    @staticmethod
    def build_eigrp_commands(
        as_number: int = 100,
        auto_summary: bool = False,
        networks: Optional[List[Dict[str, str]]] = None,
        passive_interfaces: Optional[List[str]] = None,
        router_id: Optional[str] = None,
    ) -> List[str]:
        """Generate Cisco IOS commands to configure EIGRP routing process."""
        cmds = [f"router eigrp {as_number}"]
        if not auto_summary:
            cmds.append("no auto-summary")
        if router_id:
            cmds.append(f"eigrp router-id {router_id}")

        for n in (networks or []):
            net = n.get("network")
            wildcard = n.get("wildcard") or n.get("wildcard_mask")
            if net:
                if wildcard:
                    cmds.append(f"network {net} {wildcard}")
                else:
                    cmds.append(f"network {net}")

        for p_if in (passive_interfaces or []):
            cmds.append(f"passive-interface {p_if}")

        cmds.append("exit")
        return cmds

    @staticmethod
    def build_redistribution_commands(
        target_protocol: str,
        source_protocol: str,
        metric: Optional[int] = None,
        subnets: bool = True,
        process_id_or_as: Optional[int] = 1,
    ) -> List[str]:
        """Generate commands to redistribute a source protocol into target routing protocol."""
        target_lower = target_protocol.lower()
        source_lower = source_protocol.lower()
        cmds = []

        if target_lower == "ospf":
            cmds.append(f"router ospf {process_id_or_as or 1}")
            subnets_flag = " subnets" if subnets else ""
            metric_flag = f" metric {metric}" if metric else ""
            cmds.append(f"redistribute {source_lower}{subnets_flag}{metric_flag}")
            cmds.append("exit")

        elif target_lower == "rip":
            cmds.append("router rip")
            seed_metric = metric if metric is not None else 1
            cmds.append(f"redistribute {source_lower} metric {seed_metric}")
            cmds.append("exit")

        elif target_lower == "eigrp":
            cmds.append(f"router eigrp {process_id_or_as or 100}")
            # EIGRP default seed metric: bw=10000 delay=100 reliability=255 load=1 mtu=1500
            cmds.append(f"redistribute {source_lower} metric 10000 100 255 1 1500")
            cmds.append("exit")

        return cmds

    @staticmethod
    def build_save_commands() -> List[str]:
        """Generate command to commit running configuration to NVRAM."""
        return ["write memory"]
