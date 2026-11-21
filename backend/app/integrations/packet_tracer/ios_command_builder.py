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
    def build_static_route_commands(routes: List[Dict[str, str]]) -> List[str]:
        """Generate static route statements: ip route <network> <mask> <next-hop>."""
        cmds = []
        for r in routes:
            net = r.get("network")
            mask = r.get("subnet_mask")
            next_hop = r.get("next_hop")
            if net and mask and next_hop:
                cmds.append(f"ip route {net} {mask} {next_hop}")
        return cmds

    @staticmethod
    def build_save_commands() -> List[str]:
        """Generate command to commit running configuration to NVRAM."""
        return ["write memory"]
