"""Tests for Task 13.3 — PNETLab Lab Discovery & Topology Retrieval."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.integrations.pnetlab import (
    PNETLabClient,
    PNETLabSettings,
    PNETLabDiscoveryResult,
    PNETLabLabMetadata,
    PNETLabTopologyData,
)
from app.integrations.pnetlab.exceptions import PNETLabAPIError, PNETLabAuthenticationError
from app.schemas.untm import DeviceRole, UNTMTopology

api_client = TestClient(app)


def _make_authenticated_client(handler) -> PNETLabClient:
    client = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80))
    client._http._transport = httpx.MockTransport(handler)
    client.auth._is_authenticated = True
    client.auth._username = "Nick1999"
    client.auth._last_validated_at = datetime.now(timezone.utc)
    client.auth._session_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    client._http.cookies.set("token", "valid_token_abc")
    client._http.cookies.set("XSRF-TOKEN", "xsrf_val_123")
    return client


def test_01_list_labs_and_folders_dict_format():
    """Verify lab & folder discovery parses PNETLab getOwnLabs dict response."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert "/store/public/admin/labs/getOwnLabs" in str(request.url)
        assert request.headers.get("X-XSRF-TOKEN") == "xsrf_val_123"
        return httpx.Response(
            200,
            json={
                "code": 200,
                "status": "success",
                "data": {
                    "folders": [{"name": "CCNA", "path": "/CCNA"}],
                    "labs": [
                        {
                            "id": "101",
                            "name": "OSPF_Core",
                            "path": "/CCNA/OSPF_Core.unl",
                            "description": "3-router OSPF lab",
                            "author": "Nick1999",
                            "version": "1",
                            "node_count": 3,
                            "running_nodes": 2,
                        }
                    ],
                },
            },
        )

    client = _make_authenticated_client(handler)
    res = client.list_labs("/")
    assert isinstance(res, PNETLabDiscoveryResult)
    assert len(res.folders) == 1
    assert res.folders[0].name == "CCNA"
    assert len(res.labs) == 1
    assert res.labs[0].name == "OSPF_Core"
    assert res.labs[0].path == "/CCNA/OSPF_Core.unl"
    assert res.labs[0].node_count == 3
    assert res.labs[0].running_nodes == 2
    client.close()


def test_02_open_lab_and_get_info():
    """Verify opening a lab session and retrieving lab metadata."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/api/labs/session/factory/create" in url:
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"lab_session": "sess_99"}})
        if "/api/labs/session/info" in url:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "status": "success",
                    "data": {
                        "id": "101",
                        "name": "Enterprise_Branch",
                        "description": "Branch routing lab",
                        "author": "Nick1999",
                        "version": "1.0",
                        "path": "/Enterprise_Branch.unl",
                    },
                },
            )
        return httpx.Response(404)

    client = _make_authenticated_client(handler)
    open_resp = client.open_lab("Enterprise_Branch.unl")
    assert open_resp["data"]["lab_session"] == "sess_99"

    info = client.get_lab_info()
    assert isinstance(info, PNETLabLabMetadata)
    assert info.name == "Enterprise_Branch"
    assert info.author == "Nick1999"
    client.close()


def test_03_open_lab_rejects_empty_path():
    """Verify empty lab path raises PNETLabAPIError."""
    client = _make_authenticated_client(lambda req: httpx.Response(200, json={"code": 200}))
    with pytest.raises(PNETLabAPIError):
        client.open_lab("   ")
    client.close()


def test_04_get_lab_topology_and_convert_to_untm():
    """Verify full topology retrieval and conversion into UNTMTopology with P2P and bridge links."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/api/labs/session/factory/create" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/info" in url:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "status": "success",
                    "data": {"name": "Campus_Lab", "path": "/Campus_Lab.unl", "author": "Nick1999"},
                },
            )
        if "/api/labs/session/topology" in url:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "status": "success",
                    "data": {
                        "nodes": {
                            "1": {
                                "id": 1,
                                "name": "R1",
                                "template": "vios",
                                "type": "qemu",
                                "image": "vios-adventerprisek9-m-15.6.2T",
                                "cpu": 1,
                                "ram": 512,
                                "status": 2,
                                "left": 150,
                                "top": 120,
                                "url": "telnet://192.168.113.128:32769",
                                "ethernets": {
                                    "0": {"name": "Gi0/0", "network_id": 10},
                                    "1": {"name": "Gi0/1", "network_id": 20},
                                },
                            },
                            "2": {
                                "id": 2,
                                "name": "SW1",
                                "template": "viosl2",
                                "type": "qemu",
                                "image": "vios_l2-adventerprisek9-m",
                                "cpu": 1,
                                "ram": 768,
                                "status": 2,
                                "left": 350,
                                "top": 120,
                                "ethernets": {
                                    "0": {"name": "Gi0/0", "network_id": 10},
                                },
                            },
                            "3": {
                                "id": 3,
                                "name": "PC1",
                                "template": "vpcs",
                                "type": "vpcs",
                                "status": 2,
                                "left": 550,
                                "top": 120,
                                "ethernets": {
                                    "0": {"name": "eth0", "network_id": 20},
                                },
                            },
                        },
                        "networks": {
                            "10": {"id": 10, "name": "Net-R1-SW1", "type": "bridge"},
                            "20": {"id": 20, "name": "Net-R1-PC1", "type": "bridge"},
                        },
                    },
                },
            )
        return httpx.Response(404)

    client = _make_authenticated_client(handler)
    topo_data = client.get_lab_topology("/Campus_Lab.unl")
    assert isinstance(topo_data, PNETLabTopologyData)
    assert len(topo_data.nodes) == 3
    assert len(topo_data.networks) == 2

    untm = client.labs.convert_to_untm(topo_data)
    assert isinstance(untm, UNTMTopology)
    assert untm.name == "Campus_Lab"
    assert len(untm.devices) == 3
    assert len(untm.connections) == 2

    by_id = {d.id: d for d in untm.devices}
    assert by_id["R1"].device_role == DeviceRole.ROUTER
    assert by_id["R1"].vendor == "Cisco"
    assert by_id["R1"].custom_properties["pnetlab_node_id"] == "1"
    assert by_id["SW1"].device_role == DeviceRole.SWITCH_L2
    assert by_id["PC1"].device_role == DeviceRole.PC_HOST
    client.close()


def test_05_unauthenticated_lab_discovery_rejected():
    """Verify unauthenticated calls fail cleanly with PNETLabAuthenticationError."""
    client = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80))
    with pytest.raises(PNETLabAuthenticationError):
        client.list_labs()
    client.close()


def test_06_fastapi_lab_discovery_and_import_endpoints():
    """Verify /api/pnetlab/labs, /api/pnetlab/labs/session/untm, and import-to-project endpoints."""
    # Create a project first
    proj_res = api_client.post("/api/projects", json={"name": "PNETLab Live Import Test", "topology_type": "pnetlab"})
    assert proj_res.status_code == 201
    project_id = proj_res.json()["id"]

    mock_topo = PNETLabTopologyData(
        metadata=PNETLabLabMetadata(name="MockLab", path="/MockLab.unl"),
        nodes={
            "1": {
                "id": "1",
                "name": "R1",
                "template": "vios",
                "interfaces": {"0": {"name": "Gi0/0", "network_id": 1}},
            },
            "2": {
                "id": "2",
                "name": "R2",
                "template": "vios",
                "interfaces": {"0": {"name": "Gi0/0", "network_id": 1}},
            },
        },
        networks={},
        links=[],
    )

    with patch("app.api.endpoints.pnetlab.get_pnetlab_api_client") as mock_get_client:
        mock_c = MagicMock()
        mock_get_client.return_value = mock_c
        mock_c.list_labs.return_value = PNETLabDiscoveryResult(folders=[], labs=[], current_folder="/")
        mock_c.get_lab_topology.return_value = mock_topo

        from app.integrations.pnetlab.labs import PNETLabLabService
        real_lab_svc = PNETLabLabService(mock_c)
        mock_c.labs.convert_to_untm.side_effect = real_lab_svc.convert_to_untm

        r_list = api_client.get("/api/pnetlab/labs")
        assert r_list.status_code == 200

        r_untm = api_client.get("/api/pnetlab/labs/session/untm")
        assert r_untm.status_code == 200
        assert len(r_untm.json()["devices"]) == 2
        assert len(r_untm.json()["connections"]) == 1

        r_imp = api_client.post(f"/api/pnetlab/labs/import-to-project/{project_id}")
        assert r_imp.status_code == 200
        assert len(r_imp.json()["devices"]) == 2
