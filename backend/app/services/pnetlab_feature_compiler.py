"""Feature-specific CLI compiler for PNETLab autonomous deployments.

Generates native, ready-to-execute commands for:
- VPCS hosts (static IP/gateway and DHCP client)
- Linux/Ubuntu VMs (iproute2 interface bring-up, static IP, default route, HTTP)
- Cisco IOS DHCP Server & DHCP Relay (ip helper-address + return route)
- Cisco IOS GRE Tunnels (P2P & Hub-and-Spoke) + OSPF over GRE
- Cisco IOS IPsec Site-to-Site VPN & IPsec over GRE (IKEv1 + ESP)
"""
import ipaddress
import re
from typing import Dict, List, Optional, Tuple

from app.schemas.untm import DeviceModel, DeviceRole, UNTMTopology

LINUX_TEMPLATES = ("linux", "ubuntu", "alpine", "docker", "debian")


def is_linux_template(template_name: Optional[str]) -> bool:
    """Return True if the assigned PNETLab template is a Linux host/server."""
    low = (template_name or "").lower()
    return any(t in low for t in LINUX_TEMPLATES)


def normalize_cli_if(name: str, is_iol: bool) -> str:
    """Translate Gi0/x or Fa0/x to IOL e0/x when running on Cisco IOL."""
    if is_iol and name.lower().startswith(("gi", "fa")):
        suffix = re.sub(r"^(?:gi|fa)\w*?(\d+(?:/\d+)*)$", r"\1", name, flags=re.IGNORECASE)
        if "/" in suffix:
            return f"e{suffix}"
    return name


def _find_gateway_for_host(
    host_ip: str,
    host_prefix: int,
    topology: UNTMTopology,
) -> Optional[str]:
    """Find a router interface IP in the same IPv4 subnet as the host."""
    try:
        host_net = ipaddress.IPv4Network(f"{host_ip}/{host_prefix}", strict=False)
    except ValueError:
        return None
    for dev in topology.devices:
        if dev.device_role not in (DeviceRole.ROUTER, DeviceRole.SWITCH_L3, DeviceRole.FIREWALL):
            continue
        for intf in dev.interfaces:
            if intf.ipv4_address and intf.ipv4_prefix_len is not None:
                try:
                    if ipaddress.IPv4Address(intf.ipv4_address) in host_net:
                        return intf.ipv4_address
                except ValueError:
                    continue
    return None


def compile_host_commands(
    dev: DeviceModel,
    template_name: str,
    topology: UNTMTopology,
    objective_text: str,
) -> List[str]:
    """Compile VPCS or Linux commands for a PC_HOST or Linux SERVER device."""
    obj_lower = objective_text.lower()
    name = dev.hostname or dev.id
    use_dhcp = "dhcp" in obj_lower and not any(i.ipv4_address for i in dev.interfaces)

    # Find primary IPv4 interface if present
    primary_ip: Optional[str] = None
    primary_prefix: int = 24
    for intf in dev.interfaces:
        if intf.ipv4_address:
            primary_ip = intf.ipv4_address
            primary_prefix = intf.ipv4_prefix_len if intf.ipv4_prefix_len is not None else 24
            break

    gw = _find_gateway_for_host(primary_ip, primary_prefix, topology) if primary_ip else None

    if is_linux_template(template_name):
        cmds: List[str] = [
            f"sudo hostnamectl set-hostname {name} 2>/dev/null || sudo hostname {name}",
            'IFACE=$(ip -br link | awk \'$1!="lo"{print $1; exit}\')',
            'sudo ip link set "$IFACE" up',
        ]
        if use_dhcp:
            cmds.append('sudo dhclient "$IFACE" 2>/dev/null || true')
        elif primary_ip:
            cmds.append(
                f'sudo ip addr flush dev "$IFACE" && sudo ip addr add {primary_ip}/{primary_prefix} dev "$IFACE"'
            )
            if gw:
                cmds.append(f"sudo ip route replace default via {gw}")
        if ("http" in obj_lower or "web" in obj_lower) and any(
            k in name.lower() for k in ("web", "server", "http")
        ):
            cmds.append("nohup python3 -m http.server 80 >/dev/null 2>&1 &")
        return cmds

    # VPCS host
    cmds = [f"set pcname {name}"]
    if use_dhcp:
        cmds.append("ip dhcp")
    elif primary_ip:
        cmds.append(f"ip {primary_ip}/{primary_prefix} {gw}" if gw else f"ip {primary_ip}/{primary_prefix}")
    cmds.append("save")
    return cmds


def _get_router_interfaces_with_ips(
    topology: UNTMTopology,
    template_assignments: Dict[str, str],
) -> Dict[str, List[Tuple[str, str, int, ipaddress.IPv4Network]]]:
    """Return {router_id: [(cli_if, ip, prefix, network), ...]}."""
    result: Dict[str, List[Tuple[str, str, int, ipaddress.IPv4Network]]] = {}
    for dev in topology.devices:
        if dev.device_role != DeviceRole.ROUTER:
            continue
        is_iol = "iol" in template_assignments.get(dev.id, "").lower()
        entries: List[Tuple[str, str, int, ipaddress.IPv4Network]] = []
        for idx, intf in enumerate(dev.interfaces):
            if not intf.ipv4_address or intf.ipv4_prefix_len is None:
                continue
            cli_if = normalize_cli_if(intf.name, is_iol)
            net = ipaddress.IPv4Network(f"{intf.ipv4_address}/{intf.ipv4_prefix_len}", strict=False)
            entries.append((cli_if, intf.ipv4_address, intf.ipv4_prefix_len, net))
        result[dev.id] = entries
    return result


def compile_dhcp_commands(
    topology: UNTMTopology,
    template_assignments: Dict[str, str],
    objective_text: str,
) -> Dict[str, List[str]]:
    """Generate Cisco IOS DHCP Server, DHCP Relay (ip helper-address), and return route commands."""
    if "dhcp" not in objective_text.lower():
        return {}

    routers = [d for d in topology.devices if d.device_role == DeviceRole.ROUTER]
    if not routers:
        return {}

    r_intfs = _get_router_interfaces_with_ips(topology, template_assignments)
    dhcp_srv = next((r for r in routers if "dhcp" in (r.hostname or r.id).lower()), routers[0])
    relay_rtr = next((r for r in routers if r.id != dhcp_srv.id), None)

    out: Dict[str, List[str]] = {}
    # Determine LAN subnet (prefer relay router's non-transit /24 or largest subnet, else dhcp_srv LAN)
    target_rtr = relay_rtr or dhcp_srv
    lan_candidates = sorted(
        r_intfs.get(target_rtr.id, []),
        key=lambda x: x[3].prefixlen,
    )
    if not lan_candidates:
        return {}

    lan_if, lan_gw, _, lan_net = lan_candidates[0]
    hosts = list(lan_net.hosts())
    excl_end = str(hosts[min(9, len(hosts) - 1)]) if hosts else lan_gw

    srv_cmds = [
        f"ip dhcp excluded-address {lan_gw} {excl_end}",
        "ip dhcp pool LAN",
        f"network {lan_net.network_address} {lan_net.netmask}",
        f"default-router {lan_gw}",
        "dns-server 8.8.8.8",
        "exit",
    ]

    # If DHCP server is separate from relay router, add return route + ip helper-address
    if relay_rtr is not None:
        srv_ips = r_intfs.get(dhcp_srv.id, [])
        relay_ips = r_intfs.get(relay_rtr.id, [])
        shared_pair = next(
            ((s, rl) for s in srv_ips for rl in relay_ips if s[3] == rl[3]),
            None,
        )
        if shared_pair:
            srv_transit, relay_transit = shared_pair
            srv_cmds.append(f"ip route {lan_net.network_address} {lan_net.netmask} {relay_transit[1]}")
            out[relay_rtr.id] = [
                f"interface {lan_if}",
                f"ip helper-address {srv_transit[1]}",
                "exit",
            ]

    out[dhcp_srv.id] = srv_cmds
    return out


def _extract_psk(objective_text: str) -> str:
    m = re.search(r"(?:pre-shared\s*key|psk|key)\s*[:=]?\s*([A-Za-z0-9_@#\-]{4,})", objective_text, re.IGNORECASE)
    if m and m.group(1).lower() not in ("policy", "generate", "rsa", "group"):
        return m.group(1)
    return "GITAMvpn123"


def compile_gre_ipsec_commands(
    topology: UNTMTopology,
    template_assignments: Dict[str, str],
    objective_text: str,
) -> Dict[str, List[str]]:
    """Generate GRE tunnel, OSPF-over-GRE, and IPsec (IKEv1 + ESP) commands for routers."""
    obj_lower = objective_text.lower()
    has_gre = "gre" in obj_lower or "tunnel" in obj_lower
    has_ipsec = "ipsec" in obj_lower or "vpn" in obj_lower or "isakmp" in obj_lower
    if not (has_gre or has_ipsec):
        return {}

    routers = [d for d in topology.devices if d.device_role == DeviceRole.ROUTER]
    if len(routers) < 2:
        return {}

    r_intfs = _get_router_interfaces_with_ips(topology, template_assignments)
    isp = next((r for r in routers if "isp" in (r.hostname or r.id).lower()), None)
    branches = [r for r in routers if isp is None or r.id != isp.id]
    if len(branches) < 2:
        return {}

    has_ospf = "ospf" in obj_lower
    psk = _extract_psk(objective_text)
    out: Dict[str, List[str]] = {r.id: [] for r in branches}

    # Identify each branch's WAN interface/IP (connected to ISP if present, else smallest prefixlen <=30) and LAN net
    wan_info: Dict[str, Tuple[str, str, Optional[str]]] = {}  # dev_id -> (wan_if, wan_ip, isp_ip)
    lan_info: Dict[str, List[Tuple[str, ipaddress.IPv4Network]]] = {}  # dev_id -> [(lan_if, lan_net)]

    isp_nets = {e[3]: e[1] for e in (r_intfs.get(isp.id, []) if isp else [])}
    for b in branches:
        entries = r_intfs.get(b.id, [])
        for cli_if, ip, _, net in entries:
            if isp and net in isp_nets:
                wan_info[b.id] = (cli_if, ip, isp_nets[net])
            elif net.prefixlen >= 30 and b.id not in wan_info:
                wan_info[b.id] = (cli_if, ip, None)
            else:
                lan_info.setdefault(b.id, []).append((cli_if, net))
        # Default route toward ISP when ISP exists
        if b.id in wan_info and wan_info[b.id][2]:
            out[b.id].append(f"ip route 0.0.0.0 0.0.0.0 {wan_info[b.id][2]}")

    hub = branches[0]
    spokes = branches[1:]
    if hub.id not in wan_info:
        return {}

    hub_wan_if, hub_wan_ip, _ = wan_info[hub.id]

    # IPsec Phase 1 & Phase 2 shared policy on all branch routers
    if has_ipsec:
        mode_cmd = "mode transport" if has_gre else "mode tunnel"
        for b in branches:
            out[b.id].extend([
                "crypto isakmp policy 10",
                "encryption aes 256",
                "hash sha",
                "authentication pre-share",
                "group 14",
                "lifetime 86400",
                "exit",
                f"crypto ipsec transform-set GRE-SET esp-aes 256 esp-sha-hmac",
                mode_cmd,
                "exit",
            ])

    # Pair hub with each spoke
    for idx, spoke in enumerate(spokes):
        if spoke.id not in wan_info:
            continue
        spoke_wan_if, spoke_wan_ip, _ = wan_info[spoke.id]
        tun_net = ipaddress.IPv4Network(f"10.10.{(idx + 1) * 10}.0/30")
        tun_hosts = list(tun_net.hosts())
        hub_tun_ip, spoke_tun_ip = str(tun_hosts[0]), str(tun_hosts[1])

        if has_gre:
            out[hub.id].extend([
                f"interface Tunnel{idx}",
                f"ip address {hub_tun_ip} 255.255.255.252",
                f"tunnel source {hub_wan_if}",
                f"tunnel destination {spoke_wan_ip}",
                "tunnel mode gre ip",
                *(["ip ospf network point-to-point"] if has_ospf else []),
                "no shutdown",
                "exit",
            ])
            out[spoke.id].extend([
                "interface Tunnel0",
                f"ip address {spoke_tun_ip} 255.255.255.252",
                f"tunnel source {spoke_wan_if}",
                f"tunnel destination {hub_wan_ip}",
                "tunnel mode gre ip",
                *(["ip ospf network point-to-point"] if has_ospf else []),
                "no shutdown",
                "exit",
            ])

        if has_ospf and has_gre:
            out[hub.id].extend(["router ospf 1", f"network {tun_net.network_address} 0.0.0.3 area 0", "exit"])
            out[spoke.id].extend(["router ospf 1", f"network {tun_net.network_address} 0.0.0.3 area 0", "exit"])
        elif has_gre:
            # Static routes over GRE tunnel
            for _, s_net in lan_info.get(spoke.id, []):
                out[hub.id].append(f"ip route {s_net.network_address} {s_net.netmask} {spoke_tun_ip}")
            for _, h_net in lan_info.get(hub.id, []):
                out[spoke.id].append(f"ip route {h_net.network_address} {h_net.netmask} {hub_tun_ip}")

        if has_ipsec:
            acl_num = 110 + idx * 10
            seq_num = 10 + idx * 10
            out[hub.id].extend([
                f"crypto isakmp key {psk} address {spoke_wan_ip}",
                f"access-list {acl_num} permit gre host {hub_wan_ip} host {spoke_wan_ip}"
                if has_gre
                else f"access-list {acl_num} permit ip any any",
                f"crypto map GRE-IPSEC {seq_num} ipsec-isakmp",
                f"set peer {spoke_wan_ip}",
                "set transform-set GRE-SET",
                f"match address {acl_num}",
                "exit",
            ])
            out[spoke.id].extend([
                f"crypto isakmp key {psk} address {hub_wan_ip}",
                f"access-list 110 permit gre host {spoke_wan_ip} host {hub_wan_ip}"
                if has_gre
                else "access-list 110 permit ip any any",
                "crypto map GRE-IPSEC 10 ipsec-isakmp",
                f"set peer {hub_wan_ip}",
                "set transform-set GRE-SET",
                "match address 110",
                "exit",
                f"interface {spoke_wan_if}",
                "crypto map GRE-IPSEC",
                "exit",
            ])

    if has_ipsec:
        out[hub.id].extend([f"interface {hub_wan_if}", "crypto map GRE-IPSEC", "exit"])

    return {k: v for k, v in out.items() if v}

