"""Unit and integration tests for Cisco Packet Tracer 9.0.0 Integration Bridge (Task 06)."""
import os
import sys
import socket
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.integrations.packet_tracer import (
    PacketTracerDetector,
    PacketTracerProcessManager,
    PacketTracerDeviceCatalog,
    PacketTracerBridge,
)
from app.schemas.untm import DeviceRole
from app.schemas.packet_tracer import (
    PacketTracerLaunchRequest,
    PacketTracerTerminateRequest,
)

client = TestClient(app)


# --- 1. INSTALLATION DETECTION TESTS ---

def test_1_detect_actual_packet_tracer_installation():
    """Verify that the locally installed Packet Tracer 9.0.0 executable is detected."""
    detector = PacketTracerDetector(preferred_path=settings.PACKET_TRACER_PATH)
    status = detector.detect()

    assert status.found is True
    assert status.is_valid is True
    assert status.path is not None
    assert "PacketTracer.exe" in status.path
    assert status.version is not None
    assert status.version.startswith("9.0.0")
    assert status.architecture is not None
    assert "64-bit" in status.architecture or "x64" in status.architecture
    assert status.directory is not None
    assert Path(status.directory).is_dir()
    assert status.error_message is None


def test_2_detect_missing_packet_tracer_installation(tmp_path):
    """Verify clean, structured error reporting when installation path does not exist."""
    fake_path = str(tmp_path / "NonExistent" / "bin" / "PacketTracer.exe")
    detector = PacketTracerDetector(preferred_path=fake_path)

    # Mock common paths to empty so it doesn't fall back to standard locations
    with patch("app.integrations.packet_tracer.detector.COMMON_WINDOWS_PATHS", []):
        status = detector.detect()

    assert status.found is False
    assert status.is_valid is False
    assert status.path is None
    assert status.version is None
    assert status.error_message is not None
    assert "not found" in status.error_message.lower()


def test_3_detect_invalid_corrupted_executable(tmp_path):
    """Verify that an undersized or non-PE file is rejected."""
    corrupt_file = tmp_path / "PacketTracer.exe"
    corrupt_file.write_bytes(b"Too small to be a real binary")

    detector = PacketTracerDetector(preferred_path=str(corrupt_file))
    status = detector._inspect_executable(corrupt_file)

    assert status.found is True
    assert status.is_valid is False
    assert "unusually small" in status.error_message


# --- 2. PROCESS MANAGER & PORT PROBING TESTS ---

def test_4_process_manager_pids_query():
    """Verify that process query returns a valid list of integer PIDs."""
    pm = PacketTracerProcessManager()
    pids = pm.find_running_pids()
    assert isinstance(pids, list)
    for pid in pids:
        assert isinstance(pid, int)


def test_5_ipc_port_listening_detection():
    """Verify TCP socket listening probe correctly identifies open vs closed ports."""
    # Test closed port
    closed_port = 59123
    assert PacketTracerProcessManager.is_port_listening(closed_port) is False

    # Bind a temporary listening socket on localhost
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    listening_port = srv.getsockname()[1]

    try:
        assert PacketTracerProcessManager.is_port_listening(listening_port) is True
    finally:
        srv.close()


def test_6_process_manager_mocked_launch_and_terminate():
    """Test process manager launch lifecycle with mock subprocess to verify PID tracking."""
    pm = PacketTracerProcessManager()

    mock_proc = MagicMock()
    mock_proc.pid = 44120
    mock_proc.poll.return_value = None  # running

    with patch("subprocess.Popen", return_value=mock_proc):
        success, pid, msg = pm.launch(
            executable_path=settings.PACKET_TRACER_PATH,
            ipc_port=39000,
            no_gui=True,
            timeout_seconds=5,
        )

        assert success is True
        assert pid == 44120
        assert "launched successfully" in msg.lower()
        assert pm._active_pid == 44120

        # Terminate
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="SUCCESS")
            term_success, term_pids, term_msg = pm.terminate(pid=44120)

            assert term_success is True
            assert 44120 in term_pids
            assert pm._active_pid is None


def test_7_process_manager_immediate_exit_handling():
    """Verify graceful handling when launched process exits immediately with an error code."""
    pm = PacketTracerProcessManager()

    mock_proc = MagicMock()
    mock_proc.poll.return_value = 1  # exited immediately
    mock_proc.returncode = 1

    with patch("subprocess.Popen", return_value=mock_proc):
        success, pid, msg = pm.launch(
            executable_path=settings.PACKET_TRACER_PATH,
            timeout_seconds=1,
        )

        assert success is False
        assert pid is None
        assert "exited immediately" in msg


# --- 3. DEVICE CATALOG MAPPINGS TESTS ---

def test_8_device_catalog_mappings():
    """Verify that UNTM device roles correctly map to verified Packet Tracer models."""
    catalog = PacketTracerDeviceCatalog()
    resp = catalog.get_catalog_response()

    assert resp.total_models >= 10
    assert len(resp.supported_devices) >= 10
    assert len(resp.supported_cable_types) >= 5

    # Check Router default
    router = catalog.get_default_model_for_role(DeviceRole.ROUTER)
    assert router is not None
    assert router.model_name == "2911"
    assert router.pt_device_type == "eRouter"
    assert router.pt_type_id == 0
    assert "GigabitEthernet0/0" in router.default_interfaces

    # Check Switch L2 default
    switch_l2 = catalog.get_default_model_for_role(DeviceRole.SWITCH_L2)
    assert switch_l2 is not None
    assert switch_l2.model_name == "2960-24TT"
    assert switch_l2.pt_device_type == "eSwitch"

    # Check PC Host default
    pc = catalog.get_default_model_for_role(DeviceRole.PC_HOST)
    assert pc is not None
    assert pc.model_name == "PC-PT"
    assert pc.pt_device_type == "ePc"

    # Check Server default
    server = catalog.get_default_model_for_role(DeviceRole.SERVER)
    assert server is not None
    assert server.model_name == "Server-PT"
    assert server.pt_device_type == "eServer"


# --- 4. FASTAPI ENDPOINTS INTEGRATION TESTS ---

def test_9_api_status_endpoint():
    """Verify GET /api/packet-tracer/status returns 200 and structured status."""
    res = client.get("/api/packet-tracer/status")
    assert res.status_code == 200
    data = res.json()

    assert data["bridge_service"] == "cisco-packet-tracer-bridge"
    assert data["status"] in ["ready", "available", "running", "not_found"]
    assert "installation" in data
    assert data["installation"]["found"] is True
    assert data["installation"]["version"].startswith("9.0.0")
    assert "process" in data
    assert isinstance(data["process"]["is_running"], bool)
    assert data["default_configured_path"] == settings.PACKET_TRACER_PATH


def test_10_api_catalog_endpoint():
    """Verify GET /api/packet-tracer/catalog returns 200 and catalog items."""
    res = client.get("/api/packet-tracer/catalog")
    assert res.status_code == 200
    data = res.json()

    assert data["total_models"] >= 10
    assert len(data["supported_devices"]) >= 10
    roles = [d["untm_role"] for d in data["supported_devices"]]
    assert "router" in roles
    assert "switch_l2" in roles
    assert "pc_host" in roles
    assert "server" in roles


def test_11_api_launch_missing_installation():
    """Verify POST /api/packet-tracer/launch returns 404 when executable does not exist."""
    fake_bridge = PacketTracerBridge(executable_path="D:/fake/path/PacketTracer.exe")

    with patch("app.integrations.packet_tracer.detector.COMMON_WINDOWS_PATHS", []):
        with patch("app.api.endpoints.packet_tracer.packet_tracer_bridge", fake_bridge):
            res = client.post(
                "/api/packet-tracer/launch",
                json={"timeout_seconds": 2},
            )
            assert res.status_code == 404
            assert "not found" in res.json()["detail"].lower()


def test_12_api_launch_invalid_request_payload():
    """Verify POST /api/packet-tracer/launch validates request constraints."""
    # timeout_seconds < 1 is rejected by schema validator (ge=1)
    res = client.post(
        "/api/packet-tracer/launch",
        json={"timeout_seconds": 0},
    )
    assert res.status_code == 422


def test_13_api_terminate_when_no_active_process():
    """Verify POST /api/packet-tracer/terminate handles case when no process is running."""
    with patch.object(PacketTracerProcessManager, "find_running_pids", return_value=[]):
        res = client.post(
            "/api/packet-tracer/terminate",
            json={"force": True},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "No active" in data["message"]
