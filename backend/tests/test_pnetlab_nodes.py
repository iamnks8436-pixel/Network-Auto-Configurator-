"""Tests for Task 13.4 — PNETLab Node Creation, Template Inventory, Links & Lifecycle."""
from datetime import datetime, timedelta, timezone
import httpx
import pytest

from app.integrations.pnetlab import (
    PNETLabClient,
    PNETLabSettings,
    PNETLabLabCreateRequest,
    PNETLabNodeCreateRequest,
    PNETLabP2PLinkRequest,
)
from app.schemas.untm import DeviceRole


def _make_auth_client(handler) -> PNETLabClient:
    client = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80))
    client._http._transport = httpx.MockTransport(handler)
    client.auth._is_authenticated = True
    client.auth._username = "Nick1999"
    client.auth._last_validated_at = datetime.now(timezone.utc)
    client.auth._session_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    client._http.cookies.set("token", "valid_token")
    return client


def test_01_list_templates_and_match_roles():
    """Verify template discovery distinguishes installed vs missing images and matches UNTM roles."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert "/api/list/templates/" in str(request.url)
        return httpx.Response(
            200,
            json={
                "code": 200,
                "status": "success",
                "data": {
                    "vios": "Cisco vIOS Router",
                    "viosl2": "Cisco vIOS L2 Switch",
                    "vpcs": "Virtual PC Simulator",
                    "asav.missing": "Cisco ASAv (missing)",
                },
            },
        )

    client = _make_auth_client(handler)
    templates = client.nodes.list_available_templates()
    assert len(templates) == 4

    tpl_router, err_r = client.nodes.match_device_to_template(DeviceRole.ROUTER, available_templates=templates)
    assert tpl_router is not None
    assert tpl_router.name == "vios"
    assert err_r is None

    tpl_sw, err_s = client.nodes.match_device_to_template(DeviceRole.SWITCH_L2, available_templates=templates)
    assert tpl_sw is not None
    assert tpl_sw.name == "viosl2"

    # Firewall template is marked .missing -> must return (None, reason)
    tpl_fw, err_fw = client.nodes.match_device_to_template(DeviceRole.FIREWALL, available_templates=templates)
    assert tpl_fw is None
    assert "Missing" in err_fw or "No installed" in err_fw
    client.close()


def test_02_create_lab_node_link_and_lifecycle():
    """Verify lab creation, node provisioning, P2P link, start/stop/wipe, and console port query."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if "/api/labs/session/factory/create" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if url.endswith("/api/labs"):
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/nodes/add" in url or "/api/labs/session/nodes/edit" in url:
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"id": 1}})
        if "/api/labs/session/networks/p2p" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/nodes/start" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/nodes/stop" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/nodes/wipe" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/nodestatus" in url:
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"1": 2}})
        if "/api/labs/session/nodes/port" in url:
            return httpx.Response(200, json={"code": 200, "status": "success", "data": 32769})
        return httpx.Response(404)

    client = _make_auth_client(handler)

    client.nodes.create_lab(PNETLabLabCreateRequest(path="/", name="AutoLab"))
    nid = client.nodes.create_node(PNETLabNodeCreateRequest(name="R1", template="vios", cpu=1, ram=512, ethernet=4))
    assert nid == "1"

    client.nodes.create_p2p_link(PNETLabP2PLinkRequest(name="Link1", src_id="1", src_if="0", dest_id="2", dest_if="0"))
    client.nodes.start_node("1")
    statuses = client.nodes.wait_for_nodes_running(["1"], timeout_sec=1.0, poll_interval_sec=0.05)
    assert statuses["1"] == 2

    summary = client.nodes.get_node_summary("1", name="R1")
    assert summary.is_running is True
    assert summary.console_port == 32769
    assert summary.telnet_url == "telnet://192.168.113.128:32769"

    client.nodes.recover_node("1")
    assert any("/nodes/wipe" in c for c in calls)
    client.close()

