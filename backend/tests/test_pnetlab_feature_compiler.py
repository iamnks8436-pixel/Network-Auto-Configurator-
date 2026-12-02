"""Unit tests for Phase 14 PNETLab feature compiler (DHCP, GRE, IPsec, Linux, VPCS)."""
from unittest.mock import MagicMock

from app.integrations.pnetlab.config import PNETLabSettings
from app.integrations.pnetlab.client import PNETLabClient
from app.integrations.pnetlab.console import ConsoleCommandResult
from app.schemas.untm import DeviceModel, DeviceRole, InterfaceModel, UNTMTopology
from app.services.pnetlab_feature_compiler import (
    compile_dhcp_commands,
    compile_gre_ipsec_commands,
    compile_host_commands,
)


def test_01_dhcp_server_relay_and_vpcs_dhcp():
    topo = UNTMTopology(
        name="DHCP-Lab",
        devices=[
            DeviceModel(
                id="DHCP-R",
                hostname="DHCP-R",
                device_role=DeviceRole.ROUTER,
                interfaces=[InterfaceModel(id="Fa0/0", name="Fa0/0", ipv4_address="10.0.0.1", ipv4_prefix_len=30)],
            ),
            DeviceModel(
                id="R1",
                hostname="R1",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Fa0/0", name="Fa0/0", ipv4_address="10.0.0.2", ipv4_prefix_len=30),
                    InterfaceModel(id="Fa0/1", name="Fa0/1", ipv4_address="192.168.10.1", ipv4_prefix_len=24),
                ],
            ),
            DeviceModel(id="VPC4", hostname="VPC4", device_role=DeviceRole.PC_HOST),
        ],
    )
    tpls = {"DHCP-R": "iol", "R1": "iol", "VPC4": "vpcs"}
    obj = "Configure DHCP server on DHCP-R with DHCP relay on R1 and DHCP clients on VPC4"

    dhcp_cmds = compile_dhcp_commands(topo, tpls, obj)
    assert any("ip dhcp excluded-address 192.168.10.1 192.168.10.10" in c for c in dhcp_cmds["DHCP-R"])
    assert any("network 192.168.10.0 255.255.255.0" in c for c in dhcp_cmds["DHCP-R"])
    assert any("ip route 192.168.10.0 255.255.255.0 10.0.0.2" in c for c in dhcp_cmds["DHCP-R"])
    assert any("ip helper-address 10.0.0.1" in c for c in dhcp_cmds["R1"])

    vpc_cmds = compile_host_commands(topo.devices[2], "vpcs", topo, obj)
    assert vpc_cmds == ["set pcname VPC4", "ip dhcp", "save"]


def test_02_linux_ubuntu_server_and_client_commands_and_deployer():
    topo = UNTMTopology(
        name="Linux-Lab",
        devices=[
            DeviceModel(
                id="R1",
                hostname="R1",
                device_role=DeviceRole.ROUTER,
                interfaces=[InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="192.168.10.1", ipv4_prefix_len=24)],
            ),
            DeviceModel(
                id="WEB-SERVER",
                hostname="WEB-SERVER",
                device_role=DeviceRole.SERVER,
                interfaces=[InterfaceModel(id="ens3", name="ens3", ipv4_address="192.168.10.10", ipv4_prefix_len=24)],
            ),
        ],
    )
    cmds = compile_host_commands(topo.devices[1], "linux", topo, "Configure Ubuntu Linux WEB-SERVER with HTTP")
    joined = "\n".join(cmds)
    assert "192.168.10.10/24" in joined
    assert "default via 192.168.10.1" in joined
    assert "http.server 80" in joined

    mock_sess = MagicMock()
    mock_sess.send_commands.return_value = [
        ConsoleCommandResult(command=c, output="ok", success=True) for c in cmds
    ]
    client = PNETLabClient(PNETLabSettings(HOST="127.0.0.1", PORT=80))
    res = client.deployer.deploy_to_node(
        node_id="2",
        device_name="WEB-SERVER",
        commands=cmds,
        is_linux=True,
        session=mock_sess,
    )
    assert res.success is True
    # Linux mode must NOT send Cisco IOS enable/configure terminal/write memory
    sent_single = [call.args[0] for call in mock_sess.send_command.call_args_list]
    assert "enable" not in sent_single
    assert "write memory" not in sent_single


def test_03_hub_and_spoke_ospf_over_gre_and_ipsec():
    topo = UNTMTopology(
        name="HubSpoke-GRE-IPsec",
        devices=[
            DeviceModel(
                id="ISP",
                hostname="ISP",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="200.1.1.2", ipv4_prefix_len=30),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.2.1", ipv4_prefix_len=30),
                    InterfaceModel(id="Gi0/2", name="Gi0/2", ipv4_address="200.1.3.1", ipv4_prefix_len=30),
                ],
            ),
            DeviceModel(
                id="R1",
                hostname="R1",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="192.168.10.1", ipv4_prefix_len=24),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.1.1", ipv4_prefix_len=30),
                ],
            ),
            DeviceModel(
                id="R2",
                hostname="R2",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="192.168.20.1", ipv4_prefix_len=24),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.2.2", ipv4_prefix_len=30),
                ],
            ),
            DeviceModel(
                id="R3",
                hostname="R3",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="192.168.30.1", ipv4_prefix_len=24),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.3.2", ipv4_prefix_len=30),
                ],
            ),
        ],
    )
    tpls = {"ISP": "iol", "R1": "iol", "R2": "iol", "R3": "iol"}
    obj = "Configure OSPF over GRE and IPsec over GRE in a Hub-and-Spoke network with key GITAMvpn123"
    res = compile_gre_ipsec_commands(topo, tpls, obj)

    r1_txt = "\n".join(res["R1"])
    r2_txt = "\n".join(res["R2"])
    r3_txt = "\n".join(res["R3"])

    assert "interface Tunnel0" in r1_txt and "interface Tunnel1" in r1_txt
    assert "ip ospf network point-to-point" in r1_txt
    assert "crypto isakmp policy 10" in r1_txt and "group 14" in r1_txt
    assert "mode transport" in r1_txt
    assert "crypto isakmp key GITAMvpn123 address 200.1.2.2" in r1_txt
    assert "crypto map GRE-IPSEC" in r1_txt
    assert "tunnel destination 200.1.1.1" in r2_txt
    assert "tunnel destination 200.1.1.1" in r3_txt


def test_04_point_to_point_gre_static_routes():
    topo = UNTMTopology(
        name="GRE-Static",
        devices=[
            DeviceModel(
                id="ISP",
                hostname="ISP",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="200.1.1.2", ipv4_prefix_len=30),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.2.1", ipv4_prefix_len=30),
                ],
            ),
            DeviceModel(
                id="R1",
                hostname="R1",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="192.168.10.1", ipv4_prefix_len=24),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.1.1", ipv4_prefix_len=30),
                ],
            ),
            DeviceModel(
                id="R2",
                hostname="R2",
                device_role=DeviceRole.ROUTER,
                interfaces=[
                    InterfaceModel(id="Gi0/0", name="Gi0/0", ipv4_address="192.168.20.1", ipv4_prefix_len=24),
                    InterfaceModel(id="Gi0/1", name="Gi0/1", ipv4_address="200.1.2.2", ipv4_prefix_len=30),
                ],
            ),
        ],
    )
    res = compile_gre_ipsec_commands(topo, {"ISP": "iol", "R1": "iol", "R2": "iol"}, "Configure GRE tunnel between R1 and R2 with static routes")
    assert "ip route 192.168.20.0 255.255.255.0 10.10.10.2" in res["R1"]
    assert "ip route 192.168.10.0 255.255.255.0 10.10.10.1" in res["R2"]

