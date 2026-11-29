"""Tests for PNETLab VM Readiness Detection, Polling, and Recovery.

Validates:
1. Operational states:
   - 'VM unreachable'
   - 'server starting'
   - 'server ready'
   - 'authentication required'
   - 'authenticated'
2. Polling timeouts, retries, and dynamic state transitions.
3. Recovery when the VM powers on without requiring backend restart.
4. Seamless integration with manual CAPTCHA-assisted login.
5. FastAPI REST endpoints for readiness and status.
"""
from typing import Tuple, Optional
from unittest.mock import patch, MagicMock
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.integrations.pnetlab import (
    PNETLabClient,
    PNETLabSettings,
    PNETLabReadinessState,
    PNETLabReadinessReport,
    PNETLabReadinessDetector,
)

test_api_client = TestClient(app)


# ---------------------------------------------------------------------------
# Test 01: State 'VM unreachable' (TCP Socket Fails / VM Powered Off)
# ---------------------------------------------------------------------------
def test_01_readiness_state_vm_unreachable():
    """Verify 'VM unreachable' is reported when TCP port connection fails."""
    settings = PNETLabSettings(HOST="192.168.113.128", PORT=80)
    detector = PNETLabReadinessDetector(settings)

    with patch.object(detector._health_checker, "check_tcp_port", return_value=(False, None)):
        report = detector.check_state()

    assert report.state == PNETLabReadinessState.VM_UNREACHABLE
    assert report.state.value == "VM unreachable"
    assert report.is_ready is False
    assert report.tcp_reachable is False
    assert report.http_reachable is False
    assert "unreachable" in report.message.lower()


# ---------------------------------------------------------------------------
# Test 02: State 'server starting' (TCP Open, HTTP Connection Refused/Reset)
# ---------------------------------------------------------------------------
def test_02_readiness_state_server_starting_http_fails():
    """Verify 'server starting' is reported when TCP connects but web server does not answer."""
    settings = PNETLabSettings(HOST="192.168.113.128", PORT=80)
    detector = PNETLabReadinessDetector(settings)

    with patch.object(detector._health_checker, "check_tcp_port", return_value=(True, 2.5)):
        with patch.object(detector._health_checker, "check_http_service", return_value=(False, None, None)):
            report = detector.check_state()

    assert report.state == PNETLabReadinessState.SERVER_STARTING
    assert report.state.value == "server starting"
    assert report.is_ready is False
    assert report.tcp_reachable is True
    assert report.http_reachable is False
    assert "still starting" in report.message.lower()


# ---------------------------------------------------------------------------
# Test 03: State 'server starting' (TCP Open, HTTP 502/503 Gateway Starting)
# ---------------------------------------------------------------------------
def test_03_readiness_state_server_starting_gateway_502():
    """Verify 'server starting' is reported when web proxy returns 502 Bad Gateway during boot."""
    settings = PNETLabSettings(HOST="192.168.113.128", PORT=80)
    detector = PNETLabReadinessDetector(settings)

    with patch.object(detector._health_checker, "check_tcp_port", return_value=(True, 3.1)):
        with patch.object(detector._health_checker, "check_http_service", return_value=(True, 502, "Apache/2.4")):
            report = detector.check_state()

    assert report.state == PNETLabReadinessState.SERVER_STARTING
    assert report.is_ready is False
    assert report.http_status_code == 502


# ---------------------------------------------------------------------------
# Test 04: State 'server ready' (Web Interface Responding, No Client Auth)
# ---------------------------------------------------------------------------
def test_04_readiness_state_server_ready_without_client():
    """Verify 'server ready' is reported when web service is healthy and no client is checking auth."""
    settings = PNETLabSettings(HOST="192.168.113.128", PORT=80)
    detector = PNETLabReadinessDetector(settings)

    with patch.object(detector._health_checker, "check_tcp_port", return_value=(True, 1.8)):
        with patch.object(detector._health_checker, "check_http_service", return_value=(True, 200, "Apache/2.4.29")):
            report = detector.check_state()

    assert report.state == PNETLabReadinessState.SERVER_READY
    assert report.state.value == "server ready"
    assert report.is_ready is True
    assert report.tcp_reachable is True
    assert report.http_reachable is True
    assert report.http_status_code == 200
    assert "ready" in report.message.lower()


# ---------------------------------------------------------------------------
# Test 05: State 'authentication required' (Web Ready, Client Not Logged In)
# ---------------------------------------------------------------------------
def test_05_readiness_state_auth_required():
    """Verify 'authentication required' is reported when server is ready but client has no active session."""
    client = PNETLabClient()
    client.auth._is_authenticated = False

    with patch.object(client.readiness._health_checker, "check_tcp_port", return_value=(True, 2.1)):
        with patch.object(client.readiness._health_checker, "check_http_service", return_value=(True, 200, "Apache/2.4.29")):
            with patch.object(client.auth, "validate_session", return_value=(False, None)):
                report = client.check_readiness()

    assert report.state == PNETLabReadinessState.AUTH_REQUIRED
    assert report.state.value == "authentication required"
    assert report.is_ready is True
    assert report.is_authenticated is False
    assert "authentication required" in report.message.lower()
    client.close()


# ---------------------------------------------------------------------------
# Test 06: State 'authenticated' (Web Ready, Valid Session Exists)
# ---------------------------------------------------------------------------
def test_06_readiness_state_authenticated():
    """Verify 'authenticated' is reported when server is ready and validated session exists."""
    client = PNETLabClient()
    client.auth._is_authenticated = True
    client.auth._username = "Nick1999"

    with patch.object(client.readiness._health_checker, "check_tcp_port", return_value=(True, 1.5)):
        with patch.object(client.readiness._health_checker, "check_http_service", return_value=(True, 200, "Apache/2.4.29")):
            with patch.object(client.auth, "validate_session", return_value=(True, {"username": "Nick1999"})):
                report = client.check_readiness()

    assert report.state == PNETLabReadinessState.AUTHENTICATED
    assert report.state.value == "authenticated"
    assert report.is_ready is True
    assert report.is_authenticated is True
    assert "Nick1999" in report.message
    client.close()


# ---------------------------------------------------------------------------
# Test 07: Polling with State Transitions (VM Unreachable -> Starting -> Ready)
# ---------------------------------------------------------------------------
def test_07_poll_until_ready_with_state_transitions():
    """Verify poller transitions through boot states until reaching ready state."""
    settings = PNETLabSettings(HOST="192.168.113.128", PORT=80)
    detector = PNETLabReadinessDetector(settings)

    # Sequence of checks during boot:
    # 1. TCP down (VM unreachable)
    # 2. TCP up, HTTP down (server starting)
    # 3. TCP up, HTTP 200 (server ready)
    tcp_responses = [(False, None), (True, 2.0), (True, 1.5)]
    http_responses = [(False, None, None), (True, 200, "Apache/2.4.29")]

    states_observed = []

    def callback(r: PNETLabReadinessReport):
        states_observed.append(r.state.value)

    with patch.object(detector._health_checker, "check_tcp_port", side_effect=tcp_responses):
        with patch.object(detector._health_checker, "check_http_service", side_effect=http_responses):
            report = detector.poll_until_ready(
                timeout_sec=5.0,
                poll_interval_sec=0.01,
                callback=callback,
            )

    assert report.is_ready is True
    assert report.state == PNETLabReadinessState.SERVER_READY
    assert "VM unreachable" in states_observed
    assert "server starting" in states_observed
    assert "server ready" in states_observed


# ---------------------------------------------------------------------------
# Test 08: Polling Timeout Handling
# ---------------------------------------------------------------------------
def test_08_poll_until_ready_timeout():
    """Verify poller reports clean timeout without crashing when VM remains unreachable."""
    settings = PNETLabSettings(HOST="192.168.113.128", PORT=80)
    detector = PNETLabReadinessDetector(settings)

    with patch.object(detector._health_checker, "check_tcp_port", return_value=(False, None)):
        report = detector.poll_until_ready(
            timeout_sec=0.15,
            poll_interval_sec=0.03,
        )

    assert report.is_ready is False
    assert report.state == PNETLabReadinessState.VM_UNREACHABLE
    assert report.details.get("timeout_exceeded") is True
    assert "timed out" in report.message.lower()


# ---------------------------------------------------------------------------
# Test 09: Dynamic Recovery Without Backend Restart
# ---------------------------------------------------------------------------
def test_09_recovery_without_backend_restart():
    """Verify that a single persistent client recovers immediately when VM powers on."""
    client = PNETLabClient()

    # Phase 1: VM is powered off
    with patch.object(client.readiness._health_checker, "check_tcp_port", return_value=(False, None)):
        r1 = client.check_readiness()
        assert r1.is_ready is False
        assert r1.state == PNETLabReadinessState.VM_UNREACHABLE

    # Phase 2: User powers on VM in VMware (no backend reload or client re-instantiation)
    with patch.object(client.readiness._health_checker, "check_tcp_port", return_value=(True, 2.0)):
        with patch.object(client.readiness._health_checker, "check_http_service", return_value=(True, 200, "Apache/2.4.29")):
            with patch.object(client.auth, "validate_session", return_value=(False, None)):
                r2 = client.check_readiness()
                assert r2.is_ready is True
                assert r2.state == PNETLabReadinessState.AUTH_REQUIRED

    client.close()


# ---------------------------------------------------------------------------
# Test 10: Seamless Transition to CAPTCHA Handoff
# ---------------------------------------------------------------------------
def test_10_seamless_transition_to_captcha_handoff():
    """Verify ensure_ready_and_initiate_captcha proceeds once server is ready."""
    settings = PNETLabSettings(USERNAME="Nick1999", PASSWORD="TestPassword123")
    client = PNETLabClient(settings)

    # Server becomes ready
    with patch.object(client.readiness, "poll_until_ready") as mock_wait:
        mock_wait.return_value = PNETLabReadinessReport(
            state=PNETLabReadinessState.AUTH_REQUIRED,
            is_ready=True,
            host=settings.HOST,
            port=settings.PORT,
            tcp_reachable=True,
            http_reachable=True,
            http_status_code=200,
            message="Server ready",
        )

        with patch.object(client, "initiate_captcha_handoff") as mock_handoff:
            from app.integrations.pnetlab.models import PNETLabCaptchaHandoff
            mock_handoff.return_value = PNETLabCaptchaHandoff(
                login_url="http://192.168.113.128/store/public/auth/login/offline",
                username="Nick1999",
                message="CAPTCHA required",
            )

            handoff = client.ensure_ready_and_initiate_captcha(timeout_sec=5.0)
            assert handoff.username == "Nick1999"
            assert "login/offline" in handoff.login_url

    client.close()


# ---------------------------------------------------------------------------
# Test 11: FastAPI Endpoints for Readiness & Status
# ---------------------------------------------------------------------------
def test_11_fastapi_readiness_endpoints():
    """Verify FastAPI routes /api/pnetlab/readiness, /api/pnetlab/wait-for-readiness, and /api/pnetlab/status."""
    with patch("app.api.endpoints.pnetlab.get_pnetlab_api_client") as mock_get_client:
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        mock_client.settings.HOST = "192.168.113.128"
        mock_client.settings.PORT = 80
        mock_client.check_readiness.return_value = PNETLabReadinessReport(
            state=PNETLabReadinessState.AUTH_REQUIRED,
            is_ready=True,
            host="192.168.113.128",
            port=80,
            tcp_reachable=True,
            http_reachable=True,
            http_status_code=200,
            message="Ready for login",
        )
        mock_client.wait_for_readiness.return_value = PNETLabReadinessReport(
            state=PNETLabReadinessState.SERVER_READY,
            is_ready=True,
            host="192.168.113.128",
            port=80,
            tcp_reachable=True,
            http_reachable=True,
            http_status_code=200,
            message="Ready",
        )
        from app.integrations.pnetlab.models import PNETLabHealthStatus, PNETLabSessionInfo
        mock_client.check_health.return_value = PNETLabHealthStatus(
            is_healthy=True,
            host="192.168.113.128",
            port=80,
            tcp_reachable=True,
            http_reachable=True,
        )
        mock_client.session_info = PNETLabSessionInfo(
            username=None,
            is_authenticated=False,
        )

        # 1. GET /api/pnetlab/readiness
        res1 = test_api_client.get("/api/pnetlab/readiness")
        assert res1.status_code == 200
        data1 = res1.json()
        assert data1["state"] == "authentication required"
        assert data1["is_ready"] is True

        # 2. POST /api/pnetlab/wait-for-readiness
        res2 = test_api_client.post(
            "/api/pnetlab/wait-for-readiness",
            json={"timeout_sec": 10.0, "poll_interval_sec": 1.0},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["state"] == "server ready"
        assert data2["is_ready"] is True

        # 3. GET /api/pnetlab/status
        res3 = test_api_client.get("/api/pnetlab/status")
        assert res3.status_code == 200
        data3 = res3.json()
        assert data3["service"] == "pnetlab-integration"
        assert "readiness" in data3
        assert "health" in data3
        assert "session" in data3


def test_12_health_checker_online_tcp_unpacking():
    """Verify PNETLabHealthChecker.run_full_check handles online TCP ports without ValueError."""
    from app.integrations.pnetlab.health import PNETLabHealthChecker
    checker = PNETLabHealthChecker(PNETLabSettings(HOST="192.168.113.128", PORT=80))
    with patch.object(checker, "check_tcp_port", return_value=(True, 4.2)):
        with patch.object(checker, "check_http_service", return_value=(True, 200, "Apache/2.4.29")):
            status = checker.run_full_check()
    assert status.is_healthy is True
    assert status.tcp_reachable is True
    assert status.https_reachable is True


