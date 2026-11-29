"""Tests for Task 13.5 (Telnet Console) and Task 13.6 (Configuration Deployment)."""
import socket
import threading
import time
import httpx
import pytest

from app.integrations.pnetlab import (
    PNETLabClient,
    PNETLabSettings,
    PNETLabConsoleSession,
    PNETLabConfigDeployResult,
)
from app.integrations.pnetlab.console import IAC, DO, WILL, strip_telnet_iac
from app.integrations.pnetlab.exceptions import PNETLabConnectionError


def _start_mock_ios_telnet_server():
    """Start a real local TCP socket server simulating a Cisco IOS Telnet console."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    port = srv.getsockname()[1]
    stop_flag = threading.Event()

    def _serve():
        while not stop_flag.is_set():
            srv.settimeout(0.2)
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            def _handle(c: socket.socket):
                try:
                    # Send Telnet IAC negotiation + Cisco initial config dialog
                    c.sendall(bytes([IAC, DO, 1, IAC, WILL, 3]))
                    c.sendall(b"\r\nWould you like to enter the initial configuration dialog? [yes/no]: ")
                    c.settimeout(2.0)
                    buf = ""
                    in_conf = False
                    while not stop_flag.is_set():
                        try:
                            data = c.recv(1024)
                            if not data:
                                break
                            text = strip_telnet_iac(data)
                            buf += text
                            while "\n" in buf or "\r" in buf:
                                line, _, rest = buf.partition("\n")
                                if "\r" in line and not _:
                                    line, _, rest = buf.partition("\r")
                                buf = rest
                                cmd = line.strip()
                                if not cmd:
                                    continue
                                if cmd.lower() == "no":
                                    c.sendall(b"\r\nRouter>")
                                elif cmd.lower() == "enable":
                                    c.sendall(b"\r\nRouter#")
                                elif cmd.lower() == "terminal length 0":
                                    c.sendall(b"\r\nRouter#")
                                elif cmd.lower() == "show running-config":
                                    c.sendall(b"\r\nhostname Router\r\n!\r\nRouter#")
                                elif cmd.lower() in ("configure terminal", "conf t"):
                                    in_conf = True
                                    c.sendall(b"\r\nRouter(config)#")
                                elif cmd.lower() == "end":
                                    in_conf = False
                                    c.sendall(b"\r\nRouter#")
                                elif cmd.lower() == "badcommand":
                                    c.sendall(b"\r\n% Invalid input detected at '^' marker.\r\nRouter(config)#")
                                elif cmd.lower() == "write memory":
                                    c.sendall(b"\r\nBuilding configuration...\r\n[OK]\r\nRouter#")
                                else:
                                    prompt = b"\r\nRouter(config)#" if in_conf else b"\r\nRouter#"
                                    c.sendall(prompt)
                        except socket.timeout:
                            continue
                except OSError:
                    pass
                finally:
                    c.close()

            threading.Thread(target=_handle, args=(conn,), daemon=True).start()

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    return srv, port, stop_flag


def test_01_telnet_iac_stripping():
    """Verify RFC 854 IAC negotiation sequences are stripped cleanly."""
    raw = bytes([IAC, DO, 24, IAC, WILL, 3]) + b"Router#"
    assert strip_telnet_iac(raw) == "Router#"


def test_02_console_connect_wait_ready_and_commands():
    """Verify real socket Telnet session handles initial dialog, enable mode, and IOS error detection."""
    srv, port, stop_flag = _start_mock_ios_telnet_server()
    try:
        sess = PNETLabConsoleSession(host="127.0.0.1", port=port, node_name="R1", connect_timeout=2.0, read_timeout=3.0)
        sess.connect()
        banner = sess.wait_for_ready(timeout_sec=5.0)
        assert "Router" in banner

        res_ok = sess.send_command("show running-config")
        assert res_ok.success is True
        assert "hostname Router" in res_ok.output

        res_bad = sess.send_command("badcommand")
        assert res_bad.success is False
        assert "Invalid input" in (res_bad.error_message or "")

        sess.close()
    finally:
        stop_flag.set()
        srv.close()


def test_03_console_connection_refused():
    """Verify unreachable Telnet port raises PNETLabConnectionError cleanly."""
    sess = PNETLabConsoleSession(host="127.0.0.1", port=59998, node_name="R_DEAD", connect_timeout=0.3)
    with pytest.raises(PNETLabConnectionError):
        sess.connect()


def test_04_config_deployer_backup_apply_save_and_partial_failure():
    """Verify PNETLabConfigDeployer backs up config, applies commands, saves, and detects errors."""
    srv, port, stop_flag = _start_mock_ios_telnet_server()
    try:
        client = PNETLabClient(PNETLabSettings(HOST="127.0.0.1", PORT=80))
        sess = PNETLabConsoleSession(host="127.0.0.1", port=port, node_name="R1", connect_timeout=2.0, read_timeout=3.0)
        sess.connect()
        sess.wait_for_ready(timeout_sec=5.0)

        # 1. Successful deployment
        res = client.deployer.deploy_to_node(
            node_id="1",
            device_name="R1",
            commands=["hostname R1-CORE", "interface Gi0/0", "ip address 10.0.0.1 255.255.255.0", "no shutdown"],
            session=sess,
        )
        assert isinstance(res, PNETLabConfigDeployResult)
        assert res.success is True
        assert res.saved is True
        assert res.backup_config is not None
        assert "hostname Router" in res.backup_config
        assert len(client.deployer.history) == 1

        # 2. Partial failure detection
        res_fail = client.deployer.deploy_to_node(
            node_id="1",
            device_name="R1",
            commands=["badcommand"],
            session=sess,
        )
        assert res_fail.success is False
        assert res_fail.commands_failed == 1
        assert res_fail.saved is False

        sess.close()
        client.close()
    finally:
        stop_flag.set()
        srv.close()

