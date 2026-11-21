"""Switch VLAN, port mode (access/trunk), and management SVI configuration planner."""
from typing import Dict, List, Tuple, Any, Optional
from app.core.logging import logger
from app.integrations.packet_tracer.ios_command_builder import IOSCommandBuilder


class SwitchConfigurationPlanner:
    """Plans VLAN and switchport modes for Catalyst switches."""

    @staticmethod
    def plan_switch_configuration(
        switch_dev: Dict[str, Any],
        connections: List[Dict[str, Any]],
        device_lookup: Dict[str, Any],
        addressing_plan: Dict[str, Dict[str, Any]],
        resolved_ports: Dict[str, Dict[str, str]],  # dev_id -> {src_if: resolved_port}
    ) -> Dict[str, Any]:
        """Generate port mode assignments, VLAN definitions, and management SVI commands for a switch.

        Returns:
            {
                "vlans": [{"vlan_id": int, "name": str}],
                "access_ports": [{"port": str, "vlan_id": int, "peer": str}],
                "trunk_ports": [{"port": str, "native_vlan": int, "peer": str}],
                "management": {"vlan_id": int, "ip_address": str, "subnet_mask": str, "default_gateway": str},
                "commands": List[str],
            }
        """
        sw_id = str(switch_dev.get("id"))
        sw_name = switch_dev.get("hostname", sw_id)

        vlans: Dict[int, str] = {1: "default"}
        access_ports: List[Dict[str, Any]] = []
        trunk_ports: List[Dict[str, Any]] = []

        # Find connections touching this switch
        for conn in connections:
            src_id = str(conn.get("source_device_id"))
            dst_id = str(conn.get("destination_device_id") or conn.get("target_device_id"))
            src_if = conn.get("source_interface")
            dst_if = conn.get("destination_interface") or conn.get("target_interface")

            if src_id == sw_id:
                local_if = src_if
                peer_id = dst_id
            elif dst_id == sw_id:
                local_if = dst_if
                peer_id = src_id
            else:
                continue

            peer_dev = device_lookup.get(peer_id)
            if not peer_dev:
                continue
            peer_role = str(peer_dev.get("device_role", "")).lower()
            peer_name = peer_dev.get("hostname", peer_id)

            # Get resolved physical port from Task 09 (e.g. Gi0/0 -> GigabitEthernet0/1)
            resolved_port = resolved_ports.get(sw_id, {}).get(local_if, local_if)

            # Check if UNTM specified a VLAN on this interface
            vlan_id = 1
            for iface in switch_dev.get("interfaces", []):
                if iface.get("name") == local_if and iface.get("vlan_id"):
                    vlan_id = int(iface.get("vlan_id"))
                    vlans[vlan_id] = f"VLAN_{vlan_id}"

            if "switch" in peer_role:
                # Switch-to-Switch connection is Trunk
                trunk_ports.append({
                    "port": resolved_port,
                    "native_vlan": 1,
                    "peer": peer_name,
                })
            else:
                # Switch-to-Router or Switch-to-Host
                access_ports.append({
                    "port": resolved_port,
                    "vlan_id": vlan_id,
                    "peer": peer_name,
                })

        # Management SVI
        mgmt_info = addressing_plan.get(sw_id, {}).get("Vlan1", {})
        mgmt_plan = None
        if mgmt_info.get("ip_address"):
            mgmt_plan = {
                "vlan_id": 1,
                "ip_address": mgmt_info.get("ip_address"),
                "subnet_mask": mgmt_info.get("subnet_mask", "255.255.255.0"),
                "default_gateway": mgmt_info.get("default_gateway"),
            }

        # Generate IOS commands
        commands: List[str] = []

        # 1. Create VLANs (skip default VLAN 1)
        for vid, vname in vlans.items():
            if vid > 1:
                commands.extend(IOSCommandBuilder.build_switch_vlan_commands(vid, vname))

        # 2. Configure Access Ports
        for ap in access_ports:
            commands.extend(IOSCommandBuilder.build_switch_access_port_commands(
                port_name=ap["port"],
                vlan_id=ap["vlan_id"],
                no_shutdown=True,
            ))

        # 3. Configure Trunk Ports
        for tp in trunk_ports:
            commands.extend(IOSCommandBuilder.build_switch_trunk_port_commands(
                port_name=tp["port"],
                native_vlan=tp["native_vlan"],
                no_shutdown=True,
            ))

        # 4. Configure Management SVI
        if mgmt_plan:
            commands.extend(IOSCommandBuilder.build_switch_management_commands(
                vlan_id=mgmt_plan["vlan_id"],
                ip_address=mgmt_plan["ip_address"],
                subnet_mask=mgmt_plan["subnet_mask"],
                default_gateway=mgmt_plan["default_gateway"],
            ))

        # 5. Save config
        commands.append("end")
        commands.append("write memory")

        return {
            "vlans": [{"vlan_id": k, "name": v} for k, v in vlans.items()],
            "access_ports": access_ports,
            "trunk_ports": trunk_ports,
            "management": mgmt_plan,
            "commands": commands,
        }

