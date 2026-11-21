"""Unit and integration tests for PTMP IPC protocol, transport, client, and API endpoints."""
import socket
import threading
import time
import pytest
from datetime import datetime
from fastapi.testclient import TestClient

from app.main import app
from app.integrations.packet_tracer.ptmp import (
    PTMPClient,
    PTMPSessionState,
    PTMPTransport,
    compute_md5_challenge_response,
    build_negotiation_frame,
    parse_negotiation_response,
    build_auth_request_frame,
    parse_auth_challenge,
    build_auth_response_frame,
    parse_auth_status,
    build_keep_alive_frame,
    build_disconnect_frame,
)
from app.integrations.packet_tracer.ptmp.protocol import (
    format_timestamp,
    build_frame,
    parse_tokens,
)
from app.integrations.packet_tracer.ptmp.exceptions import (
    PTMPError,
    PTMPProtocolError,
    PTMPConnectionError,
    PTMPTimeoutError,
)
from app.integrations.packet_tracer.registration import PacketTracerRegistrationManager

client = TestClient(app)


# --- 1. Protocol Low-level Framing Tests ---

def test_01_format_timestamp():
    ts = format_timestamp()
    assert len(ts) == 14
    assert ts.isdigit()


def test_02_md5_challenge_response():
    challenge = "13TUn4n3Ko3bEyD8jlgqc9m07W3u1i5X"
    secret = "cisco"
    # Pre-calculated MD5 for ("13TUn4n3Ko3bEyD8jlgqc9m07W3u1i5X" + "cisco")
    expected = "B22B5432220A6F689CA45929BE8E04E2"
    result = compute_md5_challenge_response(challenge, secret)
    assert result == expected
    assert len(result) == 32
    assert result.isupper()


def test_03_build_frame():
    # Frame format: <len>\0<type>\0<payload>
    frame = build_frame(6, "")
    assert frame == b"2\x006\x00"

    frame_with_payload = build_frame(2, "net.test\x00")
    # body is "2\0net.test\0" (length = 11)
    assert frame_with_payload == b"11\x002\x00net.test\x00"


def test_04_parse_tokens():
    raw = b"96\x001\x00PTMP\x001\x00{uuid}\x00"
    tokens = parse_tokens(raw)
    assert tokens == ["96", "1", "PTMP", "1", "{uuid}"]


def test_05_build_negotiation_frame():
    frame = build_negotiation_frame(client_uid="{test-client-uid}", timestamp="20261121120000")
    assert b"PTMP" in frame
    assert b"{test-client-uid}" in frame
    assert b"20261121120000" in frame
    # starts with length followed by \0 and Type 0
    tokens = parse_tokens(frame)
    assert tokens[1] == "0"
    assert tokens[2] == "PTMP"
    assert tokens[3] == "1"


def test_06_parse_negotiation_response_success():
    raw = (
        b"96\x001\x00PTMP\x001\x00{66618825-06e0-43b8-b7aa-be766de438c5}\x00"
        b"1\x001\x001\x004\x0020261121181040\x002000000\x00:PTVER9.0.0.0810\x00"
    )
    tokens = parse_tokens(raw)
    data = parse_negotiation_response(tokens)
    assert data["signature"] == "PTMP"
    assert data["version"] == 1
    assert data["server_uid"] == "{66618825-06e0-43b8-b7aa-be766de438c5}"
    assert data["pt_version"] == "9.0.0.0810"
    assert data["encoding"] == 1
    assert data["authentication"] == 4


def test_07_parse_negotiation_response_errors():
    with pytest.raises(PTMPProtocolError, match="expected >=12 tokens"):
        parse_negotiation_response(["1", "2"])

    # Wrong type
    with pytest.raises(PTMPProtocolError, match="Expected negotiation response"):
        parse_negotiation_response(["10", "99", "PTMP", "1", "s", "1", "1", "1", "4", "ts", "200", "ver"])


def test_08_auth_framing_and_parsing():
    # AuthRequest
    req = build_auth_request_frame("net.netacad.cisco.ipctest")
    tokens = parse_tokens(req)
    assert tokens[1] == "2"
    assert tokens[2] == "net.netacad.cisco.ipctest"

    # AuthChallenge
    challenge_tokens = ["35", "3", "CHALLENGE_STRING_12345"]
    c_str = parse_auth_challenge(challenge_tokens)
    assert c_str == "CHALLENGE_STRING_12345"

    # AuthResponse
    resp = build_auth_response_frame("app1", "CHALLENGE_STRING_12345", "secret123")
    r_tokens = parse_tokens(resp)
    assert r_tokens[1] == "4"
    assert r_tokens[2] == "app1"
    assert len(r_tokens[3]) == 32

    # AuthStatus true
    ok, msg = parse_auth_status(["5", "5", "true"])
    assert ok is True
    assert "successful" in msg

    # AuthStatus false
    ok, msg = parse_auth_status(["5", "5", "false"])
    assert ok is False
    assert "rejected" in msg

    # Disconnect (Type 7) during auth
    ok, msg = parse_auth_status(["3", "7", "Custom disconnect reason"])
    assert ok is False
    assert "Custom disconnect reason" in msg


def test_09_keep_alive_and_disconnect_frames():
    ka = build_keep_alive_frame()
    assert ka == b"2\x006\x00"

    disc = build_disconnect_frame("User closed")
    tokens = parse_tokens(disc)
    assert tokens[1] == "7"
    assert tokens[2] == "User closed"


# --- 2. Mock Server Integration Tests ---

class MockPTMPServer:
    """Mock TCP PTMP server for verified bidirectional testing."""

    def __init__(self, auth_succeeds: bool = True):
        self.auth_succeeds = auth_succeeds
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind(("127.0.0.1", 0))
        self.port = self.server_sock.getsockname()[1]
        self.server_sock.listen(1)
        self.is_running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _read_frame(self, conn: socket.socket) -> bytes:
        len_buf = bytearray()
        while True:
            b = conn.recv(1)
            if not b or b == b"\x00":
                break
            len_buf.extend(b)
        if not len_buf:
            return b""
        total_len = int(len_buf.decode("ascii"))
        body = conn.recv(total_len)
        return bytes(len_buf) + b"\x00" + body

    def _run(self):
        try:
            self.server_sock.settimeout(2.0)
            conn, _ = self.server_sock.accept()
            conn.settimeout(2.0)

            # 1. Read negotiation request
            req = self._read_frame(conn)
            if not req:
                conn.close()
                return

            # Send negotiation response
            body = (
                b"1\x00PTMP\x001\x00{mock-server-uid}\x00"
                b"1\x001\x001\x004\x0020261121120000\x002000000\x00:PTVER9.0.0.0810\x00"
            )
            resp = f"{len(body)}\x00".encode("ascii") + body
            conn.sendall(resp)

            # 2. Read AuthRequest
            auth_req = self._read_frame(conn)
            if not auth_req:
                conn.close()
                return

            # Send AuthChallenge
            challenge_body = b"3\x00mock_challenge_12345\x00"
            conn.sendall(f"{len(challenge_body)}\x00".encode("ascii") + challenge_body)

            # 3. Read AuthResponse
            auth_resp = self._read_frame(conn)
            if not auth_resp:
                conn.close()
                return

            if self.auth_succeeds:
                # Send AuthStatus true
                status_body = b"5\x00true\x00"
                conn.sendall(f"{len(status_body)}\x00".encode("ascii") + status_body)

                # Keep reading frames until disconnect or closed
                while self.is_running:
                    try:
                        frame = self._read_frame(conn)
                        if not frame:
                            break
                    except Exception:
                        break
            else:
                # Send Disconnect (Type 7)
                disc_body = b"7\x00Unauthorized application\x00"
                conn.sendall(f"{len(disc_body)}\x00".encode("ascii") + disc_body)

            conn.close()
        except Exception:
            pass
        finally:
            try:
                self.server_sock.close()
            except Exception:
                pass

    def stop(self):
        self.is_running = False
        try:
            self.server_sock.close()
        except Exception:
            pass


def test_10_ptmp_client_mock_success():
    server = MockPTMPServer(auth_succeeds=True)
    time.sleep(0.05)

    client_ptmp = PTMPClient(host="127.0.0.1", port=server.port, timeout=2.0)
    try:
        success = client_ptmp.connect()
        assert success is True
        assert client_ptmp.state == PTMPSessionState.IPC_READY
        assert client_ptmp.is_ipc_ready is True
        assert client_ptmp.server_uid == "{mock-server-uid}"
        assert client_ptmp.pt_version == "9.0.0.0810"

        # KeepAlive
        ka_ok = client_ptmp.send_keepalive()
        assert ka_ok is True

        # Disconnect
        disc_ok = client_ptmp.disconnect()
        assert disc_ok is True
        assert client_ptmp.state == PTMPSessionState.DISCONNECTED
    finally:
        client_ptmp.disconnect()
        server.stop()


def test_11_ptmp_client_mock_auth_rejection():
    server = MockPTMPServer(auth_succeeds=False)
    time.sleep(0.05)

    client_ptmp = PTMPClient(host="127.0.0.1", port=server.port, timeout=2.0)
    try:
        success = client_ptmp.connect()
        assert success is False
        assert client_ptmp.state == PTMPSessionState.ERROR
        assert client_ptmp.auth_blocker_reason is not None
        assert "Configure Apps" in client_ptmp.auth_blocker_reason
    finally:
        client_ptmp.disconnect()
        server.stop()


def test_12_ptmp_client_connection_refused():
    # Pick a random unused port
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    unused_port = s.getsockname()[1]
    s.close()

    client_ptmp = PTMPClient(host="127.0.0.1", port=unused_port, timeout=0.5)
    success = client_ptmp.connect()
    assert success is False
    assert client_ptmp.state == PTMPSessionState.ERROR
    assert "TCP connection failed" in (client_ptmp.error_message or "")


# --- 3. API Endpoints Tests ---

def test_13_api_ipc_status():
    resp = client.get("/api/packet-tracer/ipc/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "connected" in data
    assert "state" in data
    assert "client_uid" in data
    assert "host" in data
    assert "port" in data


def test_14_api_ipc_connect_and_disconnect():
    # Pick an unused port to test failed connect through API
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    unused_port = s.getsockname()[1]
    s.close()

    resp = client.post(
        "/api/packet-tracer/ipc/connect",
        json={
            "host": "127.0.0.1",
            "port": unused_port,
            "app_id": "net.test",
            "secret": "cisco",
            "timeout": 1.0,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is False
    assert data["state"] == "ERROR"
    assert "failed" in (data["error_message"] or "").lower()

    # Disconnect
    disc_resp = client.post("/api/packet-tracer/ipc/disconnect")
    assert disc_resp.status_code == 200
    disc_data = disc_resp.json()
    assert disc_data["success"] is True

    # Re-verify status
    stat_resp = client.get("/api/packet-tracer/ipc/status")
    assert stat_resp.status_code == 200
    assert stat_resp.json()["state"] == "DISCONNECTED"


# --- 4. ExApp Registration and Compound Framing Tests ---

def test_15_compound_auth_status_parsing():
    # Compound response where Type 5 (true) is immediately followed by Type 7 (Cep Disabled)
    tokens = ["7", "5", "true\x0015\x007\x00Cep Disabled\x00"]
    ok, msg = parse_auth_status(tokens)
    assert ok is False
    assert "Cep Disabled" in msg

    # Clean auth status with trailing delimiter
    tokens_clean = ["5", "5", "true\x00"]
    ok, msg = parse_auth_status(tokens_clean)
    assert ok is True
    assert "successful" in msg

    # Unrecognized status
    tokens_other = ["5", "5", "pending"]
    ok, msg = parse_auth_status(tokens_other)
    assert ok is False


def test_16_registration_manager_detection():
    reg_mgr = PacketTracerRegistrationManager()
    meta_path = reg_mgr.get_meta_utility_path()
    # If PT 9.0 is installed, meta.exe is found in bin/
    if meta_path:
        assert "meta.exe" in meta_path.lower()
    
    ext_dir = reg_mgr.get_extensions_dir()
    if ext_dir:
        assert "extensions" in ext_dir.lower()

    nac_dir = reg_mgr.get_nac_extension_dir()
    if nac_dir:
        assert "nac" in nac_dir.lower()


def test_17_registration_status_query():
    reg_mgr = PacketTracerRegistrationManager()
    status = reg_mgr.get_registration_status()
    assert isinstance(status, dict)
    assert "is_registered" in status
    assert "meta_utility_found" in status
    assert "shared_secret" in status
    assert status["app_id"] == "net.netacad.cisco.ipctest"
    assert "SIMULATION_MODE" in status["privileges"]
    assert status["loading_mode"] == "ON_DEMAND"


def test_18_api_registration_status_endpoint():
    resp = client.get("/api/packet-tracer/registration/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "is_registered" in data
    assert "meta_utility_found" in data
    assert "app_id" in data
    assert "privileges" in data
    assert isinstance(data["privileges"], list)


def test_19_api_registration_generate_endpoint():
    reg_mgr = PacketTracerRegistrationManager()
    if not reg_mgr.get_meta_utility_path():
        pytest.skip("meta.exe not found on host, skipping generator execution test")

    resp = client.post(
        "/api/packet-tracer/registration/generate",
        json={
            "app_id": "net.netacad.cisco.ipctest",
            "shared_secret": "cisco",
            "app_name": "Network Auto-Configurator",
            "version": "1.0",
            "pt_version": "9.0",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_registered"] is True
    assert data["has_certificate"] is True
    assert data["file_size_bytes"] > 0
    assert data["pta_file_path"] is not None
    assert "nac.pta" in data["pta_file_path"]
