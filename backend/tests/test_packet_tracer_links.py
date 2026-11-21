"""Unit and integration tests for Cisco Packet Tracer 9.0.0 Automatic Cable & Link Creation Engine (Task 09)."""
import uuid
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.models.project import Project
from app.schemas.untm import UNTMTopology, ConnectionModel, DeviceModel, DeviceRole, LinkType
from app.schemas.packet_tracer import (
    PTMPLinkBuildItem,
    PTMPLinkBuildRequest,
    PTMPLinkBuildStatusResponse,
)
from app.integrations.packet_tracer.cable_mapping import (
    resolve_cable_type,
    PT_CONNECT_TYPE_ETHERNET_STRAIGHT,
    PT_CONNECT_TYPE_ETHERNET_CROSS,
    PT_CONNECT_TYPE_FIBER_SINGLEMODE,
    PT_CONNECT_TYPE_SERIAL,
    PT_CONNECT_TYPE_AUTO,
)
from app.integrations.packet_tracer.interface_mapping import (
    normalize_interface_name,
    resolve_interface_for_device,
)
from app.integrations.packet_tracer.workspace import (
    PacketTracerWorkspaceClient,
    PARAM_TYPE_INT,
    PARAM_TYPE_STRING,
    PARAM_TYPE_QSTRING,
)
from app.integrations.packet_tracer.connection_tracker import (
    PacketTracerConnectionTracker,
    connection_tracker,
)
from app.integrations.packet_tracer.link_builder import PacketTracerLinkBuilder
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError


# --- 1. CABLE MAPPING TESTS ---

def test_01_cable_mapping_standard_link_types():
    """Verify mapping of UNTM LinkType to verified Packet Tracer ConnectType constants."""
    # GigabitEthernet -> Straight-Through (8100)
    c_type, label, warn = resolve_cable_type(link_type=LinkType.GIGABIT_ETHERNET)
    assert c_type == PT_CONNECT_TYPE_ETHERNET_STRAIGHT
    assert label == "straight"
    assert warn is None

    # Serial -> Serial (8106)
    c_type, label, warn = resolve_cable_type(link_type=LinkType.SERIAL)
    assert c_type == PT_CONNECT_TYPE_SERIAL
    assert label == "serial"

    # Fiber -> Fiber (8103)
    c_type, label, warn = resolve_cable_type(link_type=LinkType.FIBER)
    assert c_type == PT_CONNECT_TYPE_FIBER_SINGLEMODE
    assert label == "fiber"


def test_02_cable_mapping_explicit_hints():
    """Verify cable resolution using explicit hints."""
    # Crossover hint
    c_type, label, _ = resolve_cable_type(cable_hint="crossover")
    assert c_type == PT_CONNECT_TYPE_ETHERNET_CROSS
    assert label == "crossover"

    # Auto hint
    c_type, label, _ = resolve_cable_type(cable_hint="auto")
    assert c_type == PT_CONNECT_TYPE_AUTO
    assert label == "auto"

    # Fallback to straight when unspecified
    c_type, label, _ = resolve_cable_type()
    assert c_type == PT_CONNECT_TYPE_ETHERNET_STRAIGHT
    assert label == "straight"


# --- 2. INTERFACE MAPPING & ADAPTATION TESTS ---

def test_03_interface_normalization():
    """Verify normalization of diverse interface abbreviations into standard Cisco syntax."""
    assert normalize_interface_name("Gi0/0") == "GigabitEthernet0/0"
    assert normalize_interface_name("gi0/1") == "GigabitEthernet0/1"
    assert normalize_interface_name("fa0/24") == "FastEthernet0/24"
    assert normalize_interface_name("se0/0/0") == "Serial0/0/0"
    assert normalize_interface_name("te0/1") == "TenGigabitEthernet0/1"
    assert normalize_interface_name("eth0") == "Ethernet0"


def test_04_interface_resolution_exact_match():
    """Verify exact interface match when device has the requested port."""
    port, warn = resolve_interface_for_device(
        requested_intf="Gi0/0",
        device_name="R1",
        device_model="2911",
        available_ports=["GigabitEthernet0/0", "GigabitEthernet0/1", "GigabitEthernet0/2"],
    )
    assert port == "GigabitEthernet0/0"
    assert warn is None


def test_05_interface_resolution_switch_offset():
    """Verify switch 0-index offset adaptation (Gi0/0 -> GigabitEthernet0/1)."""
    port, warn = resolve_interface_for_device(
        requested_intf="Gi0/0",
        device_name="SW1",
        device_model="2960-24TT",
    )
    assert port == "GigabitEthernet0/1"
    assert warn is not None
    assert "Adapted" in warn or "mapped" in warn.lower()


def test_06_interface_resolution_host_adaptation():
    """Verify host port adaptation (eth0 -> FastEthernet0)."""
    port, warn = resolve_interface_for_device(
        requested_intf="eth0",
        device_name="PC1",
        device_model="PC-PT",
    )
    assert port == "FastEthernet0"


def test_07_interface_collision_and_busy_port_handling():
    """Verify that already-allocated ports trigger assignment of the next free port."""
    allocated = {"GigabitEthernet0/0"}
    port, warn = resolve_interface_for_device(
        requested_intf="Gi0/0",
        device_name="R1",
        device_model="2911",
        available_ports=["GigabitEthernet0/0", "GigabitEthernet0/1", "GigabitEthernet0/2"],
        allocated_ports=allocated,
    )
    assert port == "GigabitEthernet0/1"
    assert warn is not None
    assert "already allocated" in warn


# --- 3. WORKSPACE LINK FRAMING & SERIALIZATION TESTS ---

def test_08_workspace_create_link_framing():
    """Verify PTMP frame construction for createLink."""
    mock_client = MagicMock()
    mock_client.is_connected = True
    mock_client.is_ipc_ready = True
    mock_client.transport.recv_frame.return_value = b"14\x00102\x001\x002\x00true\x00"

    ws = PacketTracerWorkspaceClient(client=mock_client)
    res = ws.create_link(
        src_dev="R1",
        src_port="GigabitEthernet0/0",
        dst_dev="SW1",
        dst_port="FastEthernet0/1",
        connect_type=PT_CONNECT_TYPE_ETHERNET_STRAIGHT,
    )
    assert res is True
    assert mock_client.transport.send_frame.called

    sent_frame = mock_client.transport.send_frame.call_args[0][0]
    tokens = sent_frame.split(b"\x00")
    assert tokens[1] == b"100"  # Type IPCMessageLTV
    assert tokens[9] == b"createLink"
    # Param 1: QString (type 9) -> "R1"
    assert tokens[10] == b"9"
    assert tokens[11] == b"R1"
    # Param 2: String (type 8) -> "GigabitEthernet0/0"
    assert tokens[12] == b"8"
    assert tokens[13] == b"GigabitEthernet0/0"
    # Param 3: QString (type 9) -> "SW1"
    assert tokens[14] == b"9"
    assert tokens[15] == b"SW1"
    # Param 4: String (type 8) -> "FastEthernet0/1"
    assert tokens[16] == b"8"
    assert tokens[17] == b"FastEthernet0/1"
    # Param 5: Int (type 4) -> 8100
    assert tokens[18] == b"4"
    assert tokens[19] == b"8100"
    # Terminator: void (type 0)
    assert tokens[20] == b"0"


def test_09_workspace_delete_link_and_link_count():
    """Verify PTMP frame construction for deleteLink and getLinkCount."""
    mock_client = MagicMock()
    mock_client.is_connected = True
    mock_client.is_ipc_ready = True

    ws = PacketTracerWorkspaceClient(client=mock_client)

    # Test deleteLink
    mock_client.transport.recv_frame.return_value = b"14\x00102\x001\x002\x00true\x00"
    ok = ws.delete_link("R1", "GigabitEthernet0/0")
    assert ok is True

    # Test getLinkCount
    mock_client.transport.recv_frame.return_value = b"12\x00102\x002\x004\x007\x00"
    count = ws.get_link_count()
    assert count == 7


# --- 4. CONNECTION TRACKER TESTS ---

def test_10_connection_tracker_lifecycle_and_cancellation():
    """Verify link build lifecycle tracking, item updates, and cancellation tokens."""
    tracker = PacketTracerConnectionTracker()
    proj_id = "test-link-lifecycle"

    items = [
        PTMPLinkBuildItem(
            untm_connection_id="c1",
            source_untm_device_id="d1",
            source_dev_name="R1",
            source_port="GigabitEthernet0/0",
            dest_untm_device_id="d2",
            dest_dev_name="SW1",
            dest_port="FastEthernet0/1",
            cable_type="straight",
            connect_type_id=8100,
        ),
        PTMPLinkBuildItem(
            untm_connection_id="c2",
            source_untm_device_id="d2",
            source_dev_name="SW1",
            dest_port="FastEthernet0/2",
            dest_untm_device_id="d3",
            dest_dev_name="PC1",
            source_port="FastEthernet0",
            cable_type="straight",
            connect_type_id=8100,
        ),
    ]

    status = tracker.init_build(proj_id, items)
    assert status.status == "building"
    assert status.total_links == 2

    # Update item 1
    tracker.update_link_status(proj_id, "c1", status="success")
    mid = tracker.get_status(proj_id)
    assert mid.created_count == 1

    # Request cancellation
    tracker.request_cancellation(proj_id)
    assert tracker.is_cancelled(proj_id) is True

    final = tracker.complete_build(proj_id)
    assert final.status == "cancelled"
    assert tracker.is_cancelled(proj_id) is False


# --- 5. LINK BUILDER ORCHESTRATION TESTS ---

def test_11_link_builder_preview_generation(db_session):
    """Verify link builder preview generation for a valid UNTM project."""
    proj = Project(
        name="Link Preview Project",
        topology_data={
            "schema_version": "1.1.0",
            "metadata": {
                "packet_tracer_build": {
                    "mappings": {
                        "d1": {"pt_final_name": "R1_HQ", "pt_model": "2911"},
                        "d2": {"pt_final_name": "SW1_Core", "pt_model": "2960-24TT"},
                    }
                }
            },
            "devices": [
                {"id": "d1", "name": "R1", "hostname": "R1", "device_role": "router"},
                {"id": "d2", "name": "SW1", "hostname": "SW1", "device_role": "switch_l2"},
            ],
            "connections": [
                {
                    "id": "c1",
                    "source_device_id": "d1",
                    "source_interface": "Gi0/0",
                    "destination_device_id": "d2",
                    "destination_interface": "Gi0/1",
                    "link_type": "gigabit_ethernet",
                }
            ],
        },
    )
    db_session.add(proj)
    db_session.commit()

    mock_client = MagicMock()
    mock_client.is_ipc_ready = False
    builder = PacketTracerLinkBuilder(ipc_client=mock_client)

    preview = builder.preview_build(project_id=proj.id, db=db_session)
    assert preview.project_id == proj.id
    assert preview.total_links == 1
    assert preview.devices_ready is True
    assert preview.links[0].source_dev_name == "R1_HQ"
    assert preview.links[0].dest_dev_name == "SW1_Core"
    assert preview.links[0].connect_type_id == PT_CONNECT_TYPE_ETHERNET_STRAIGHT


def test_12_link_builder_rejects_when_not_ipc_ready(db_session):
    """Verify that execute_build raises PTMPError when IPC is not connected."""
    proj = Project(
        name="Link Error Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [{"id": "d1", "name": "R1"}],
            "connections": [{"id": "c1", "source_device_id": "d1", "destination_device_id": "d1"}],
        },
    )
    db_session.add(proj)
    db_session.commit()

    mock_client = MagicMock()
    mock_client.is_ipc_ready = False
    builder = PacketTracerLinkBuilder(ipc_client=mock_client)

    with pytest.raises(PTMPError) as exc_info:
        builder.execute_build(
            project_id=proj.id,
            req=PTMPLinkBuildRequest(),
            db=db_session,
        )
    assert "not IPC_READY" in str(exc_info.value)


def test_13_link_builder_simulated_execution(db_session):
    """Verify simulated link creation workflow when IPC is ready."""
    proj = Project(
        name="Link Build Exec Test",
        topology_data={
            "schema_version": "1.1.0",
            "metadata": {
                "packet_tracer_build": {
                    "mappings": {
                        "d1": {"pt_final_name": "R1", "pt_model": "2911"},
                        "d2": {"pt_final_name": "SW1", "pt_model": "2960-24TT"},
                    }
                }
            },
            "devices": [
                {"id": "d1", "name": "R1", "hostname": "R1", "device_role": "router"},
                {"id": "d2", "name": "SW1", "hostname": "SW1", "device_role": "switch_l2"},
            ],
            "connections": [
                {
                    "id": "c1",
                    "source_device_id": "d1",
                    "source_interface": "Gi0/0",
                    "destination_device_id": "d2",
                    "destination_interface": "Gi0/1",
                }
            ],
        },
    )
    db_session.add(proj)
    db_session.commit()

    mock_client = MagicMock()
    mock_client.is_ipc_ready = True
    builder = PacketTracerLinkBuilder(ipc_client=mock_client)
    builder.workspace.create_link = MagicMock(return_value=True)

    result = builder.execute_build(
        project_id=proj.id,
        req=PTMPLinkBuildRequest(),
        db=db_session,
    )

    assert result.status == "completed"
    assert result.created_count == 1
    assert result.failed_count == 0
    assert result.links[0].status == "success"


# --- 6. FASTAPI API ENDPOINT INTEGRATION TESTS ---

def test_14_api_link_preview_endpoint(client, db_session):
    """Verify GET /api/packet-tracer/projects/{project_id}/build/links/preview."""
    proj = Project(
        name="API Link Preview Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [{"id": "d1", "name": "R1"}],
            "connections": [
                {
                    "id": "c1",
                    "source_device_id": "d1",
                    "source_interface": "Gi0/0",
                    "destination_device_id": "d1",
                    "destination_interface": "Gi0/1",
                }
            ],
        },
    )
    db_session.add(proj)
    db_session.commit()

    resp = client.get(f"/api/packet-tracer/projects/{proj.id}/build/links/preview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == proj.id
    assert data["total_links"] == 1


def test_15_api_link_preview_nonexistent_project(client):
    """Verify 404 response when querying link preview for nonexistent project."""
    resp = client.get(f"/api/packet-tracer/projects/{uuid.uuid4()}/build/links/preview")
    assert resp.status_code == 404


def test_16_api_link_status_endpoint(client, db_session):
    """Verify GET /api/packet-tracer/projects/{project_id}/build/links/status."""
    proj = Project(
        name="API Link Status Test",
        topology_data={"schema_version": "1.1.0", "connections": []},
    )
    db_session.add(proj)
    db_session.commit()

    resp = client.get(f"/api/packet-tracer/projects/{proj.id}/build/links/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == proj.id
    assert data["status"] in ("idle", "completed", "failed")


def test_17_api_link_cancel_endpoint(client):
    """Verify POST /api/packet-tracer/projects/{project_id}/build/links/cancel."""
    proj_id = str(uuid.uuid4())

    # Case 1: Inactive build -> success=False
    resp_inactive = client.post(f"/api/packet-tracer/projects/{proj_id}/build/links/cancel")
    assert resp_inactive.status_code == 200
    assert resp_inactive.json()["success"] is False

    # Case 2: Active build in progress -> success=True
    connection_tracker.init_build(
        project_id=proj_id,
        links=[
            PTMPLinkBuildItem(
                untm_connection_id="c1",
                source_untm_device_id="d1",
                source_dev_name="R1",
                source_port="Gi0/0",
                dest_untm_device_id="d2",
                dest_dev_name="SW1",
                dest_port="Fa0/1",
                cable_type="straight",
                connect_type_id=8100,
            )
        ],
    )
    resp_active = client.post(f"/api/packet-tracer/projects/{proj_id}/build/links/cancel")
    assert resp_active.status_code == 200
    assert resp_active.json()["success"] is True


def test_18_api_link_build_not_ready_error(client, db_session):
    """Verify POST /api/packet-tracer/projects/{project_id}/build/links returns 503 when IPC not connected."""
    proj = Project(
        name="API Link Execute Error Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [{"id": "d1", "name": "R1"}],
            "connections": [{"id": "c1", "source_device_id": "d1", "destination_device_id": "d1"}],
        },
    )
    db_session.add(proj)
    db_session.commit()

    resp = client.post(
        f"/api/packet-tracer/projects/{proj.id}/build/links",
        json={"retry_failed_only": False},
    )
    assert resp.status_code == 503
    assert "IPC" in resp.json()["detail"]

