"""PTMP Host and Server configuration executor for Cisco Packet Tracer."""
from typing import Tuple, Optional, Any
from app.core.logging import logger
from app.integrations.packet_tracer.workspace import (
    PacketTracerWorkspaceClient,
    PARAM_TYPE_STRING,
    PARAM_TYPE_QSTRING,
)

PARAM_TYPE_IPADDRESS = 10


class HostConfigurationClient:
    """Configures End Host (PC, Server) network parameters via PTMP."""

    def __init__(self, workspace: PacketTracerWorkspaceClient):
        self.workspace = workspace

    def configure_host_ip_and_gateway(
        self,
        device_name: str,
        port_name: str,
        ip_address: str,
        subnet_mask: str,
        default_gateway: Optional[str] = None,
        dns_server: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """Configure IP address, subnet mask, default gateway, and optional DNS on an End Host."""
        try:
            # 1. setIpSubnetMask(ip: IPAddress 10, mask: IPAddress 10)
            calls_set_ip = [
                ("network", []),
                ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                ("getPort", [(PARAM_TYPE_STRING, port_name)]),
                ("setIpSubnetMask", [
                    (PARAM_TYPE_IPADDRESS, ip_address),
                    (PARAM_TYPE_IPADDRESS, subnet_mask),
                ]),
            ]
            ok, val, err = self.workspace._send_ipc_calls(calls_set_ip, timeout=5.0)
            if not ok:
                return False, f"Failed to set IP/Mask on {device_name}:{port_name}: {err}"

            # 2. setDefaultGateway(gw: IPAddress 10)
            if default_gateway:
                calls_set_gw = [
                    ("network", []),
                    ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                    ("getPort", [(PARAM_TYPE_STRING, port_name)]),
                    ("setDefaultGateway", [(PARAM_TYPE_IPADDRESS, default_gateway)]),
                ]
                ok_gw, val_gw, err_gw = self.workspace._send_ipc_calls(calls_set_gw, timeout=5.0)
                if not ok_gw:
                    return False, f"Failed to set Default Gateway on {device_name}: {err_gw}"

            # 3. setDnsServerIp(dns: IPAddress 10)
            if dns_server:
                calls_set_dns = [
                    ("network", []),
                    ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                    ("getPort", [(PARAM_TYPE_STRING, port_name)]),
                    ("setDnsServerIp", [(PARAM_TYPE_IPADDRESS, dns_server)]),
                ]
                self.workspace._send_ipc_calls(calls_set_dns, timeout=5.0)

            logger.info(f"Successfully configured host {device_name}:{port_name} with IP={ip_address}/{subnet_mask}, GW={default_gateway}")
            return True, None

        except Exception as e:
            logger.error(f"Error configuring host {device_name}: {e}")
            return False, str(e)

    def read_host_configuration(
        self,
        device_name: str,
        port_name: str,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Read back configured IP address and subnet mask from a host port."""
        try:
            calls_ip = [
                ("network", []),
                ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                ("getPort", [(PARAM_TYPE_STRING, port_name)]),
                ("getIpAddress", []),
            ]
            ok_ip, val_ip, _ = self.workspace._send_ipc_calls(calls_ip, timeout=5.0)

            calls_mask = [
                ("network", []),
                ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                ("getPort", [(PARAM_TYPE_STRING, port_name)]),
                ("getSubnetMask", []),
            ]
            ok_mask, val_mask, _ = self.workspace._send_ipc_calls(calls_mask, timeout=5.0)

            ip = val_ip if ok_ip else None
            mask = val_mask if ok_mask else None
            return ip, mask
        except Exception as e:
            logger.error(f"Error reading back host configuration for {device_name}: {e}")
            return None, None

