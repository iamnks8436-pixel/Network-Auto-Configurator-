"""Unit and integration tests for Cisco Packet Tracer 9.0.0 Automatic Device Creation Engine (Task 08)."""
import uuid
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import get_db
from app.models.project import Project
from app.schemas.untm import UNTMTopology, DeviceModel, DeviceRole, DevicePosition
from app.schemas.packet_tracer import (
    PTMPDeviceBuildRequest,
    PTMPDeviceBuildItem,
    PTMPDeviceBuildStatusResponse,
)
from app.integrations.packet_tracer.mapping import (
    map_untm_device_to_pt,
    sanitize_packet_tracer_name,
    PT_DEVICE_TYPE_ROUTER,
    PT_DEVICE_TYPE_SWITCH,
    PT_DEVICE_TYPE_MULTI_LAYER_SWITCH,
    PT_DEVICE_TYPE_ASA,
    PT_DEVICE_TYPE_PC,
    PT_DEVICE_TYPE_SERVER,
    PT_DEVICE_TYPE_CLOUD,
)
from app.integrations.packet_tracer.placement import (
    calculate_device_placements,
    _resolve_coordinate_overlaps,
)
from app.integrations.packet_tracer.workspace import (
    PacketTracerWorkspaceClient,
    PARAM_TYPE_INT,
    PARAM_TYPE_STRING,
    PARAM_TYPE_DOUBLE,
    PARAM_TYPE_QSTRING,
    MSG_TYPE_IPC_MESSAGE,
    MSG_TYPE_IPC_RESPONSE,
    MSG_TYPE_IPC_ERROR,
)
from app.integrations.packet_tracer.build_tracker import PacketTracerBuildTracker, build_tracker
from app.integrations.packet_tracer.device_builder import PacketTracerDeviceBuilder
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError


# --- 1. DEVICE ROLE & MODEL MAPPING TESTS ---

def test_01_mapping_standard_device_roles():
    """Verify mapping of all standard UNTM device roles to verified Packet Tracer models and types."""
    # Router
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.ROUTER)
    assert pt_type == PT_DEVICE_TYPE_ROUTER
    assert model == "2911"
    assert label == "ROUTER"

    # Switch L2
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.SWITCH_L2)
    assert pt_type == PT_DEVICE_TYPE_SWITCH
    assert model == "2960-24TT"
    assert label == "SWITCH"

    # Switch L3 / Multilayer
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.SWITCH_L3)
    assert pt_type == PT_DEVICE_TYPE_MULTI_LAYER_SWITCH
    assert model == "3560-24PS"
    assert label == "MULTI_LAYER_SWITCH"

    # Firewall / ASA
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.FIREWALL)
    assert pt_type == PT_DEVICE_TYPE_ASA
    assert model == "5506-X"
    assert label == "ASA"

    # Host / PC
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.PC_HOST)
    assert pt_type == PT_DEVICE_TYPE_PC
    assert model == "PC-PT"
    assert label == "PC"

    # Server
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.SERVER)
    assert pt_type == PT_DEVICE_TYPE_SERVER
    assert model == "Server-PT"
    assert label == "SERVER"

    # Cloud
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.CLOUD)
    assert pt_type == PT_DEVICE_TYPE_CLOUD
    assert model == "Cloud-PT"
    assert label == "CLOUD"


def test_02_mapping_model_overrides_and_fallbacks():
    """Verify that model hints and unknown device roles fallback gracefully."""
    # Unknown role with model hint for 3650 switch
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.UNKNOWN, model_hint="Cisco Catalyst 3650-24PS")
    assert pt_type == 17  # SWITCH3650
    assert model == "3650-24PS"

    # Unknown role with model hint for ASA
    pt_type, model, label, _ = map_untm_device_to_pt(role=DeviceRole.UNKNOWN, model_hint="Adaptive Security Appliance 5506")
    assert pt_type == PT_DEVICE_TYPE_ASA
    assert model == "5506-X"

    # Unknown role without hint falls back to Router 2911 safely
    pt_type, model, label, warning = map_untm_device_to_pt(role=DeviceRole.UNKNOWN, model_hint=None)
    assert pt_type == PT_DEVICE_TYPE_ROUTER
    assert model == "2911"
    assert warning is not None


def test_03_sanitize_packet_tracer_name():
    """Verify hostname cleaning for Packet Tracer canvas compliance."""
    assert sanitize_packet_tracer_name("Core_Router_1") == "Core_Router_1"
    assert sanitize_packet_tracer_name("SW-1.corp.local") == "SW-1_corp_local"
    assert sanitize_packet_tracer_name("  Branch  Gateway  ") == "Branch_Gateway"
    assert sanitize_packet_tracer_name("") == "Device"
    # Truncate overly long name
    long_name = "A" * 60
    assert len(sanitize_packet_tracer_name(long_name)) <= 48


# --- 2. PLACEMENT & COORDINATE RESOLUTION TESTS ---

def test_04_placement_scales_existing_coordinates():
    """Verify that existing UNTM coordinates are scaled into Packet Tracer workspace bounds."""
    devices = [
        DeviceModel(id="d1", hostname="R1", device_role=DeviceRole.ROUTER, position=DevicePosition(x=100.0, y=200.0)),
        DeviceModel(id="d2", hostname="R2", device_role=DeviceRole.ROUTER, position=DevicePosition(x=500.0, y=800.0)),
    ]
    placements = calculate_device_placements(devices)

    assert "d1" in placements
    assert "d2" in placements
    x1, y1 = placements["d1"]
    x2, y2 = placements["d2"]

    # Verify bounds
    assert 50.0 <= x1 <= 1200.0
    assert 50.0 <= y1 <= 800.0
    assert 50.0 <= x2 <= 1200.0
    assert 50.0 <= y2 <= 800.0
    assert (x1, y1) != (x2, y2)


def test_05_placement_collision_resolution():
    """Verify that overlapping coordinates are detected and separated."""
    coords = {
        "dev1": (200.0, 200.0),
        "dev2": (205.0, 205.0),  # Collides (< 75px)
        "dev3": (210.0, 210.0),  # Collides
    }
    resolved = _resolve_coordinate_overlaps(coords, min_dist=75.0)
    for id_a, pt_a in resolved.items():
        for id_b, pt_b in resolved.items():
            if id_a != id_b:
                dist = ((pt_a[0] - pt_b[0]) ** 2 + (pt_a[1] - pt_b[1]) ** 2) ** 0.5
                assert dist >= 70.0


def test_06_placement_hierarchical_tiers_when_no_coords():
    """Verify automatic hierarchical placement when devices have no prior coordinates."""
    devices = [
        DeviceModel(id="d1", hostname="Core1", device_role=DeviceRole.ROUTER),
        DeviceModel(id="d2", hostname="Dist1", device_role=DeviceRole.SWITCH_L3),
        DeviceModel(id="d3", hostname="Acc1", device_role=DeviceRole.SWITCH_L2),
        DeviceModel(id="d4", hostname="PC1", device_role=DeviceRole.PC_HOST),
    ]
    placements = calculate_device_placements(devices)
    assert len(placements) == 4
    # Core should have lower Y (higher on canvas) than Distribution and Access
    y_core = placements["d1"][1]
    y_dist = placements["d2"][1]
    y_acc = placements["d3"][1]
    y_pc = placements["d4"][1]
    assert y_core < y_dist < y_acc < y_pc


# --- 3. WORKSPACE CLIENT & FRAMING TESTS ---

def test_07_workspace_add_device_frame_construction():
    """Verify serialization of Type 100 IPCMessageLTV frame for addDevice."""
    mock_client = MagicMock()
    mock_client.is_connected = True
    mock_client.is_ipc_ready = True
    # Simulate Packet Tracer returning Router0 in Type 102 response
    mock_client.transport.recv_frame.return_value = b"16\x00102\x001\x009\x00Router0\x00"

    ws = PacketTracerWorkspaceClient(client=mock_client)
    res = ws.add_device(
        device_type=PT_DEVICE_TYPE_ROUTER,
        model="2911",
        x=250.0,
        y=150.0,
    )

    assert res == "Router0"
    assert mock_client.transport.send_frame.called
    sent_frame = mock_client.transport.send_frame.call_args[0][0]

    # Frame structure: <len>\x00100\x001\x00appWindow\x000\x00getActiveWorkspace...
    tokens = sent_frame.split(b"\x00")
    assert tokens[1] == b"100"  # Message type IPCMessageLTV
    assert tokens[3] == b"appWindow"
    assert tokens[5] == b"getActiveWorkspace"
    assert tokens[7] == b"getLogicalWorkspace"
    assert tokens[9] == b"addDevice"
    # Parameter 1: int (type 4), val 0
    assert tokens[10] == b"4"
    assert tokens[11] == b"0"
    # Parameter 2: string (type 8), val "2911"
    assert tokens[12] == b"8"
    assert tokens[13] == b"2911"
    # Parameter 3: double (type 7), val 250.0
    assert tokens[14] == b"7"
    assert tokens[15] == b"250.0"
    # Parameter 4: double (type 7), val 150.0
    assert tokens[16] == b"7"
    assert tokens[17] == b"150.0"
    # Terminator: void (type 0)
    assert tokens[18] == b"0"


def test_08_workspace_rename_device_frame_qstring():
    """Verify that getDevice and setName use QString type 9 parameters."""
    mock_client = MagicMock()
    mock_client.is_connected = True
    mock_client.is_ipc_ready = True
    mock_client.transport.recv_frame.return_value = b"10\x00102\x001\x000\x00"

    ws = PacketTracerWorkspaceClient(client=mock_client)
    ok = ws.rename_device(
        old_name="Router0",
        new_name="R1_HQ",
    )

    assert ok is True
    assert mock_client.transport.send_frame.called
    sent_frame = mock_client.transport.send_frame.call_args[0][0]

    tokens = sent_frame.split(b"\x00")
    assert tokens[1] == b"100"
    assert tokens[3] == b"network"
    assert tokens[5] == b"getDevice"
    # Param 1: QString (type 9)
    assert tokens[6] == b"9"
    assert tokens[7] == b"Router0"
    assert tokens[9] == b"setName"
    # Param 2: QString (type 9)
    assert tokens[10] == b"9"
    assert tokens[11] == b"R1_HQ"


def test_09_workspace_response_parsing_success_and_error():
    """Verify parsing of Type 102 (success) and Type 101 (error) IPC frames."""
    mock_client = MagicMock()
    mock_client.is_connected = True
    mock_client.is_ipc_ready = True

    # Case 1: Type 102 success
    mock_client.transport.recv_frame.return_value = b"16\x00102\x001\x009\x00Router0\x00"
    ws = PacketTracerWorkspaceClient(client=mock_client)
    success, val, err = ws._send_ipc_calls([("appWindow", [])])
    assert success is True
    assert val == "Router0"
    assert err is None

    # Case 2: Type 101 error
    mock_client.transport.recv_frame.return_value = b"42\x00101\x002\x00network\x00Device not found\x00"
    success, val, err = ws._send_ipc_calls([("network", [])])
    assert success is False
    assert "Device not found" in err


# --- 4. BUILD TRACKER & LIFECYCLE TESTS ---

def test_10_build_tracker_lifecycle_and_cancellation():
    """Verify build state tracking, item status transitions, and cancellation tokens."""
    tracker = PacketTracerBuildTracker()
    proj_id = "test-proj-lifecycle"

    items = [
        PTMPDeviceBuildItem(
            untm_device_id="d1",
            untm_hostname="R1",
            untm_role="router",
            pt_device_type=0,
            pt_device_type_name="ROUTER",
            pt_model_name="2911",
            x=100.0,
            y=100.0,
        ),
        PTMPDeviceBuildItem(
            untm_device_id="d2",
            untm_hostname="SW1",
            untm_role="switch_l2",
            pt_device_type=1,
            pt_device_type_name="SWITCH",
            pt_model_name="2960-24TT",
            x=200.0,
            y=200.0,
        ),
    ]

    status = tracker.init_build(proj_id, items)
    assert status.status == "building"
    assert status.total_devices == 2
    assert status.created_count == 0

    # Device 1 created
    tracker.update_device_status(
        proj_id, "d1", status="success", pt_assigned_name="Router0", pt_final_name="R1"
    )
    mid_status = tracker.get_status(proj_id)
    assert mid_status.created_count == 1

    # Request cancellation before device 2
    tracker.request_cancellation(proj_id)
    assert tracker.is_cancelled(proj_id) is True

    # Complete build
    final_status = tracker.complete_build(proj_id)
    assert final_status.status == "cancelled"
    assert tracker.is_cancelled(proj_id) is False


# --- 5. DEVICE BUILDER ORCHESTRATION TESTS ---

def test_11_device_builder_preview_and_validation(db_session):
    """Verify builder preview generation with a valid UNTM project in database."""
    proj = Project(
        name="Build Preview Test Project",
        description="Testing Task 08 build preview",
        topology_type="pnetlab",
        status="imported",
        device_count=2,
        connection_count=1,
        topology_data={
            "schema_version": "1.1.0",
            "devices": [
                {
                    "id": "dev-r1",
                    "name": "Router-1",
                    "hostname": "Router-1",
                    "device_role": "router",
                    "position_x": 120.0,
                    "position_y": 140.0,
                },
                {
                    "id": "dev-sw1",
                    "name": "Switch-Core",
                    "hostname": "Switch-Core",
                    "device_role": "switch_l3",
                    "position_x": 300.0,
                    "position_y": 280.0,
                },
            ],
            "connections": [],
        },
    )
    db_session.add(proj)
    db_session.commit()

    mock_client = MagicMock()
    mock_client.is_ipc_ready = False
    builder = PacketTracerDeviceBuilder(ipc_client=mock_client)

    preview = builder.preview_build(project_id=proj.id, db=db_session)
    assert preview.project_id == proj.id
    assert preview.total_devices == 2
    assert preview.ipc_ready is False
    assert len(preview.devices) == 2
    assert preview.devices[0].pt_model_name == "2911"
    assert preview.devices[1].pt_model_name == "3560-24PS"


def test_12_device_builder_rejects_when_not_ipc_ready(db_session):
    """Verify that build execution raises PTMPError if IPC session is not ready."""
    proj = Project(
        name="Build IPC Error Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [{"id": "d1", "name": "R1", "device_role": "router"}],
        },
    )
    db_session.add(proj)
    db_session.commit()

    mock_client = MagicMock()
    mock_client.is_ipc_ready = False
    builder = PacketTracerDeviceBuilder(ipc_client=mock_client)

    with pytest.raises(PTMPError) as exc_info:
        builder.execute_build(
            project_id=proj.id,
            req=PTMPDeviceBuildRequest(),
            db=db_session,
        )
    assert "not IPC_READY" in str(exc_info.value)


def test_13_device_builder_simulated_execution(db_session):
    """Verify simulated end-to-end device creation and renaming when IPC is ready."""
    proj = Project(
        name="Build Execution Success Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [
                {"id": "d1", "name": "R1", "hostname": "R1", "device_role": "router"},
                {"id": "d2", "name": "SW1", "hostname": "SW1", "device_role": "switch_l2"},
            ],
        },
    )
    db_session.add(proj)
    db_session.commit()

    mock_client = MagicMock()
    mock_client.is_ipc_ready = True
    builder = PacketTracerDeviceBuilder(ipc_client=mock_client)

    # Mock the workspace calls
    builder.workspace.add_device = MagicMock(side_effect=["Router0", "Switch0"])
    builder.workspace.rename_device = MagicMock(return_value="OK")

    result = builder.execute_build(
        project_id=proj.id,
        req=PTMPDeviceBuildRequest(auto_rename=True),
        db=db_session,
    )

    assert result.status == "completed"
    assert result.created_count == 2
    assert result.failed_count == 0
    assert result.devices[0].pt_assigned_name == "Router0"
    assert result.devices[0].pt_final_name == "R1"
    assert result.devices[1].pt_assigned_name == "Switch0"
    assert result.devices[1].pt_final_name == "SW1"


# --- 6. FASTAPI API ENDPOINT INTEGRATION TESTS ---

def test_14_api_build_preview_endpoint(client, db_session):
    """Verify GET /api/packet-tracer/projects/{project_id}/build/preview."""
    proj = Project(
        name="API Preview Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [
                {"id": "d1", "name": "R1", "hostname": "R1", "device_role": "router"},
            ],
        },
    )
    db_session.add(proj)
    db_session.commit()

    resp = client.get(f"/api/packet-tracer/projects/{proj.id}/build/preview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == proj.id
    assert data["total_devices"] == 1
    assert data["devices"][0]["pt_model_name"] == "2911"


def test_15_api_build_preview_nonexistent_project(client):
    """Verify 404 response when querying build preview for nonexistent project."""
    resp = client.get(f"/api/packet-tracer/projects/{uuid.uuid4()}/build/preview")
    assert resp.status_code == 404


def test_16_api_build_status_endpoint(client, db_session):
    """Verify GET /api/packet-tracer/projects/{project_id}/build/status."""
    proj = Project(
        name="API Status Test",
        topology_data={"schema_version": "1.1.0", "devices": []},
    )
    db_session.add(proj)
    db_session.commit()

    resp = client.get(f"/api/packet-tracer/projects/{proj.id}/build/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == proj.id
    assert data["status"] in ("idle", "completed", "failed")


def test_17_api_build_cancel_endpoint(client):
    """Verify POST /api/packet-tracer/projects/{project_id}/build/cancel."""
    proj_id = str(uuid.uuid4())

    # Case 1: Inactive build -> success=False
    resp_inactive = client.post(f"/api/packet-tracer/projects/{proj_id}/build/cancel")
    assert resp_inactive.status_code == 200
    assert resp_inactive.json()["success"] is False

    # Case 2: Active build in progress -> success=True
    build_tracker.init_build(
        project_id=proj_id,
        devices=[
            PTMPDeviceBuildItem(
                untm_device_id="d1",
                untm_hostname="R1",
                untm_role="router",
                pt_device_type=0,
                pt_device_type_name="ROUTER",
                pt_model_name="2911",
                x=100.0,
                y=100.0,
            )
        ],
    )
    resp_active = client.post(f"/api/packet-tracer/projects/{proj_id}/build/cancel")
    assert resp_active.status_code == 200
    assert resp_active.json()["success"] is True
    assert "cancellation" in resp_active.json()["message"].lower()


def test_18_api_build_devices_not_ready_error(client, db_session):
    """Verify POST /api/packet-tracer/projects/{project_id}/build/devices returns 503 when IPC not connected."""
    proj = Project(
        name="API Build Execute Error Test",
        topology_data={
            "schema_version": "1.1.0",
            "devices": [{"id": "d1", "name": "R1", "device_role": "router"}],
        },
    )
    db_session.add(proj)
    db_session.commit()

    resp = client.post(
        f"/api/packet-tracer/projects/{proj.id}/build/devices",
        json={"retry_failed_only": False, "auto_rename": True},
    )
    # Should return 503 Service Unavailable because PTMP is not IPC_READY
    assert resp.status_code == 503
    assert "IPC" in resp.json()["detail"]
