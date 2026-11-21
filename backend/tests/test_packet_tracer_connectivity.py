"""Unit and integration tests for Task 11: Live Network Connectivity Testing & Validation Engine."""
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.packet_tracer import (
    ConnectivityTestItem,
    DeviceDiagnosticInfo,
    ConnectivityHopInfo,
    ConnectivityMatrix,
)
from app.integrations.packet_tracer.ping_parser import (
    PingParser,
    parse_ping_output,
    parse_traceroute_output,
)
from app.integrations.packet_tracer.connectivity_matrix import ConnectivityMatrixBuilder
from app.integrations.packet_tracer.connectivity_diagnostics import ConnectivityDiagnosticsEngine
from app.integrations.packet_tracer.connectivity_tracker import ConnectivityTracker
from app.integrations.packet_tracer.connectivity_planner import ConnectivityPlanner
from app.models.project import Project

client = TestClient(app)


# ==============================================================================
# 1. PING & TRACEROUTE PARSER TESTS
# ==============================================================================

def test_ping_parser_cisco_ios_100_percent():
    raw = (
        "Type escape sequence to abort.\n"
        "Sending 5, 100-byte ICMP Echos to 10.0.12.2, timeout is 2 seconds:\n"
        "!!!!!\n"
        "Success rate is 100 percent (5/5), round-trip min/avg/max = 1/2/4 ms\n"
    )
    res = PingParser.parse_cisco_ping(raw)
    assert res["status"] == "passed"
    assert res["packets_sent"] == 5
    assert res["packets_received"] == 5
    assert res["packet_loss_percent"] == 0.0
    assert res["min_rtt_ms"] == 1.0
    assert res["avg_rtt_ms"] == 2.0
    assert res["max_rtt_ms"] == 4.0


def test_ping_parser_cisco_ios_partial_loss():
    raw = (
        "Sending 5, 100-byte ICMP Echos to 10.0.23.2, timeout is 2 seconds:\n"
        ".!!!!\n"
        "Success rate is 80 percent (4/5), round-trip min/avg/max = 0/1/2 ms\n"
    )
    res = PingParser.parse_cisco_ping(raw)
    assert res["status"] == "passed"
    assert res["packets_sent"] == 5
    assert res["packets_received"] == 4
    assert res["packet_loss_percent"] == 20.0


def test_ping_parser_cisco_ios_failure():
    raw = (
        "Sending 5, 100-byte ICMP Echos to 192.168.99.1, timeout is 2 seconds:\n"
        ".....\n"
        "Success rate is 0 percent (0/5)\n"
    )
    res = PingParser.parse_cisco_ping(raw)
    assert res["status"] == "failed"
    assert res["packets_sent"] == 5
    assert res["packets_received"] == 0
    assert res["packet_loss_percent"] == 100.0


def test_ping_parser_windows_pc_success():
    raw = (
        "Pinging 192.168.1.1 with 32 bytes of data:\n"
        "Reply from 192.168.1.1: bytes=32 time=1ms TTL=255\n"
        "Reply from 192.168.1.1: bytes=32 time=0ms TTL=255\n"
        "Reply from 192.168.1.1: bytes=32 time=0ms TTL=255\n"
        "Reply from 192.168.1.1: bytes=32 time=1ms TTL=255\n\n"
        "Ping statistics for 192.168.1.1:\n"
        "    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),\n"
        "Approximate round trip times in milli-seconds:\n"
        "    Minimum = 0ms, Maximum = 1ms, Average = 0ms\n"
    )
    res = PingParser.parse_pc_ping(raw)
    assert res["status"] == "passed"
    assert res["packets_sent"] == 4
    assert res["packets_received"] == 4
    assert res["packet_loss_percent"] == 0.0
    assert res["min_rtt_ms"] == 0.0
    assert res["avg_rtt_ms"] == 0.0
    assert res["max_rtt_ms"] == 1.0


def test_ping_parser_windows_pc_timeout():
    raw = (
        "Pinging 192.168.20.99 with 32 bytes of data:\n"
        "Request timed out.\n"
        "Request timed out.\n"
        "Request timed out.\n"
        "Request timed out.\n\n"
        "Ping statistics for 192.168.20.99:\n"
        "    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss),\n"
    )
    res = PingParser.parse_pc_ping(raw)
    assert res["status"] == "timeout" or res["packet_loss_percent"] == 100.0
    assert res["packets_received"] == 0


def test_ping_parser_windows_pc_unreachable():
    raw = (
        "Pinging 10.99.99.1 with 32 bytes of data:\n"
        "Reply from 192.168.1.1: Destination host unreachable.\n"
    )
    res = PingParser.parse_pc_ping(raw)
    assert res["status"] == "failed"
    assert res["packet_loss_percent"] == 100.0


def test_traceroute_parser_multi_hop():
    raw = (
        "Tracing route to 192.168.20.10 over a maximum of 30 hops:\n\n"
        "  1   0 ms      0 ms      0 ms      192.168.1.1\n"
        "  2   1 ms      1 ms      1 ms      10.0.12.2\n"
        "  3   2 ms      1 ms      2 ms      192.168.20.10\n\n"
        "Trace complete.\n"
    )
    res = PingParser.parse_traceroute(raw)
    assert res["target_reached"] is True
    assert len(res["hops"]) == 3
    assert res["hops"][0]["hop_number"] == 1
    assert res["hops"][0]["ip_address"] == "192.168.1.1"
    assert res["hops"][1]["hop_number"] == 2
    assert res["hops"][1]["ip_address"] == "10.0.12.2"
    assert res["hops"][2]["hop_number"] == 3
    assert res["hops"][2]["ip_address"] == "192.168.20.10"


# ==============================================================================
# 2. CONNECTIVITY MATRIX BUILDER TESTS
# ==============================================================================

def test_connectivity_matrix_builder_all_pass():
    devs = ["PC1", "R1", "Server-01"]
    tests = [
        ConnectivityTestItem(
            test_id="t1",
            category="default_gateway",
            test_type="ping",
            source_device_id="1",
            source_device_name="PC1",
            source_device_role="pc",
            source_ip="192.168.1.10",
            target_device_id="2",
            target_device_name="R1",
            target_device_role="router",
            target_ip="192.168.1.1",
            command="ping 192.168.1.1",
            status="passed",
            packet_loss_percent=0.0,
            avg_rtt_ms=1.0,
        ),
        ConnectivityTestItem(
            test_id="t2",
            category="server_reachability",
            test_type="ping",
            source_device_id="1",
            source_device_name="PC1",
            source_device_role="pc",
            source_ip="192.168.1.10",
            target_device_id="3",
            target_device_name="Server-01",
            target_device_role="server",
            target_ip="192.168.20.10",
            command="ping 192.168.20.10",
            status="passed",
            packet_loss_percent=0.0,
            avg_rtt_ms=2.0,
        ),
    ]

    mat = ConnectivityMatrixBuilder.build_matrix(devs, tests)
    assert len(mat.device_names) == 3
    assert len(mat.cells) == 9
    # Self cells (PC1->PC1, R1->R1, Server-01->Server-01) are pass
    self_cells = [c for c in mat.cells if c.source_device == c.target_device]
    assert all(c.status == "pass" for c in self_cells)
    # PC1 -> R1 should be pass
    c1 = next(c for c in mat.cells if c.source_device == "PC1" and c.target_device == "R1")
    assert c1.status == "pass"
    assert c1.loss_percent == 0.0
    assert mat.pass_rate_percent > 0.0


def test_connectivity_matrix_builder_mixed_status():
    devs = ["PC1", "R1"]
    tests = [
        ConnectivityTestItem(
            test_id="t1",
            category="default_gateway",
            test_type="ping",
            source_device_id="1",
            source_device_name="PC1",
            source_device_role="pc",
            source_ip="192.168.1.10",
            target_device_id="2",
            target_device_name="R1",
            target_device_role="router",
            target_ip="192.168.1.1",
            command="ping 192.168.1.1",
            status="failed",
            packet_loss_percent=100.0,
        ),
    ]
    mat = ConnectivityMatrixBuilder.build_matrix(devs, tests)
    c1 = next(c for c in mat.cells if c.source_device == "PC1" and c.target_device == "R1")
    assert c1.status == "fail"


# ==============================================================================
# 3. DIAGNOSTICS ENGINE TESTS
# ==============================================================================

def test_diagnostics_gateway_failure():
    test = ConnectivityTestItem(
        test_id="test_gw_PC1",
        category="default_gateway",
        test_type="ping",
        source_device_id="h1",
        source_device_name="PC1",
        source_device_role="pc",
        source_ip="192.168.1.10",
        target_device_id="r1",
        target_device_name="R1",
        target_device_role="router",
        target_ip="192.168.1.1",
        command="ping 192.168.1.1",
        status="failed",
    )
    src_diag = DeviceDiagnosticInfo(
        device_name="PC1",
        device_role="pc",
        ip_addresses=["192.168.1.10"],
        default_gateway="192.168.1.1",
    )
    pri, causes, sugg = ConnectivityDiagnosticsEngine.diagnose_test_failure(
        test=test,
        source_diag=src_diag,
        target_diag=None,
        router_diags={},
    )
    assert any("default gateway" in c.lower() for c in causes)
    assert any("no shutdown" in s.lower() for s in sugg)


def test_diagnostics_missing_static_route():
    test = ConnectivityTestItem(
        test_id="test_srv_PC1_Server-01",
        category="server_reachability",
        test_type="ping",
        source_device_id="h1",
        source_device_name="PC1",
        source_device_role="pc",
        source_ip="192.168.1.10",
        target_device_id="s1",
        target_device_name="Server-01",
        target_device_role="server",
        target_ip="192.168.20.10",
        command="ping 192.168.20.10",
        status="timeout",
    )
    r1_diag = DeviceDiagnosticInfo(
        device_name="R1",
        device_role="router",
        ip_addresses=["192.168.1.1", "10.0.12.1"],
        static_routes=[],  # missing route to 192.168.20.0/24
    )
    pri, causes, sugg = ConnectivityDiagnosticsEngine.diagnose_test_failure(
        test=test,
        source_diag=None,
        target_diag=None,
        router_diags={"R1": r1_diag},
    )
    assert any("missing forward route" in c.lower() for c in causes)
    assert any("ip route" in s.lower() for s in sugg)


# ==============================================================================
# 4. CONNECTIVITY TRACKER LIFECYCLE TESTS
# ==============================================================================

def test_connectivity_tracker_lifecycle():
    tracker = ConnectivityTracker()
    test_item = ConnectivityTestItem(
        test_id="t1",
        category="default_gateway",
        test_type="ping",
        source_device_id="1",
        source_device_name="PC1",
        source_device_role="pc",
        source_ip="192.168.1.10",
        target_device_id="2",
        target_device_name="R1",
        target_device_role="router",
        target_ip="192.168.1.1",
        command="ping 192.168.1.1",
        status="pending",
    )
    mat = ConnectivityMatrix(device_names=["PC1", "R1"], cells=[])

    run_id = tracker.start_run(
        project_id="test_proj_1",
        total_tests=1,
        initial_tests=[test_item],
        initial_matrix=mat,
        device_diagnostics=[],
    )
    assert run_id is not None
    assert tracker.is_cancelled("test_proj_1") is False

    # Update result
    test_item.status = "passed"
    tracker.update_test_result("test_proj_1", test_item)

    status_resp = tracker.get_status("test_proj_1")
    assert status_resp.passed_count == 1
    assert status_resp.pass_rate_percent == 100.0

    # Cancellation test
    assert tracker.request_cancellation("test_proj_1") is True
    assert tracker.is_cancelled("test_proj_1") is True


# ==============================================================================
# 5. FASTAPI ROUTE TESTS
# ==============================================================================

def test_api_connectivity_status_idle():
    response = client.get("/api/packet-tracer/projects/non_existent_project/connectivity/status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "idle"
    assert data["total_tests"] == 0


def test_api_connectivity_cancel_when_idle():
    response = client.post("/api/packet-tracer/projects/non_existent_project/connectivity/cancel")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False


def test_api_connectivity_preview_valid_project():
    response = client.post("/api/packet-tracer/projects/9aa31d87-45dd-4d73-95e4-544aad51d87e/connectivity/preview")
    assert response.status_code == 200
    data = response.json()
    assert data["project_id"] == "9aa31d87-45dd-4d73-95e4-544aad51d87e"
    assert data["total_tests"] > 0
    assert "default_gateway" in data["categories"]
    assert "router_p2p" in data["categories"]
    assert len(data["tests"]) == data["total_tests"]
    assert data["matrix"]["device_names"] is not None


def test_api_connectivity_preview_nonexistent_project():
    response = client.post("/api/packet-tracer/projects/non_existent_project/connectivity/preview")
    assert response.status_code == 404


def test_api_connectivity_matrix_endpoint():
    response = client.get("/api/packet-tracer/projects/9aa31d87-45dd-4d73-95e4-544aad51d87e/connectivity/matrix")
    assert response.status_code == 200
    data = response.json()
    assert "device_names" in data
    assert "cells" in data


def test_api_connectivity_results_endpoint():
    response = client.get("/api/packet-tracer/projects/9aa31d87-45dd-4d73-95e4-544aad51d87e/connectivity/results")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)

