"""Comprehensive Test Suite for Task 04: PNETLab UNL XML Parser and Import Engine."""
import io
import pytest
from app.importers.pnetlab_parser import PNETLabParser, MAX_XML_SIZE_BYTES
from app.schemas.untm import DeviceRole, LinkType
from app.models.project import Project
from app.models.upload import Upload


# Verified XML Fixtures
SAMPLE_1_ROUTER_UNL = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<lab id="1" name="Single Router Lab" version="1">
  <topology>
    <nodes>
      <node id="1" name="R1" type="qemu" template="vios" count="1" image="vios-15.9" ram="1024" cpu="2" left="150" top="200">
        <interface id="0" name="Gi0/0" type="ethernet" network_id="0"/>
        <interface id="1" name="Gi0/1" type="ethernet" network_id="0"/>
      </node>
    </nodes>
  </topology>
</lab>"""

SAMPLE_P2P_ROUTERS_UNL = """<?xml version="1.0" encoding="UTF-8"?>
<lab name="P2P Lab">
  <topology>
    <nodes>
      <node id="1" name="HQ-R1" type="qemu" template="vios" left="100" top="150" ram="1024">
        <interface id="0" name="Gi0/0" type="ethernet" network_id="1"/>
      </node>
      <node id="2" name="Branch-R2" type="qemu" template="csr1000v" left="400" top="150" ram="2048">
        <interface id="0" name="Gi0/0" type="ethernet" network_id="1"/>
      </node>
    </nodes>
    <networks>
      <network id="1" name="Net-HQ-Branch" type="bridge" left="250" top="150"/>
    </networks>
  </topology>
</lab>"""

SAMPLE_ROUTER_SWITCH_UNL = """<?xml version="1.0" encoding="UTF-8"?>
<lab name="Router Switch Lab">
  <topology>
    <nodes>
      <node id="1" name="Core-R1" template="cisco_router" left="200" top="100">
        <interface id="0" name="Gi0/0" network_id="1"/>
      </node>
      <node id="2" name="Dist-SW1" template="viosl2" left="200" top="300">
        <interface id="0" name="Gi0/1" network_id="1"/>
      </node>
    </nodes>
    <networks>
      <network id="1" name="Net-R1-SW1"/>
    </networks>
  </topology>
</lab>"""

SAMPLE_MULTI_DEVICE_UNL = """<?xml version="1.0" encoding="UTF-8"?>
<lab name="Enterprise Lab">
  <topology>
    <nodes>
      <node id="1" name="R1" template="vios" left="100" top="100">
        <interface id="0" name="Gi0/0" network_id="1"/>
      </node>
      <node id="2" name="SW1" template="viosl2" left="300" top="100">
        <interface id="0" name="Gi0/0" network_id="1"/>
        <interface id="1" name="Gi0/1" network_id="2"/>
        <interface id="2" name="Gi0/2" network_id="3"/>
      </node>
      <node id="3" name="FW1" template="asav" left="300" top="300">
        <interface id="0" name="Gi0/0" network_id="2"/>
      </node>
      <node id="4" name="PC1" template="vpc" left="500" top="100">
        <interface id="0" name="eth0" network_id="3"/>
      </node>
      <node id="5" name="SRV1" template="docker" left="500" top="300">
        <interface id="0" name="eth0" network_id="2"/>
      </node>
    </nodes>
    <networks>
      <network id="1" name="Net-R1-SW1"/>
      <network id="2" name="Net-DMZ"/>
      <network id="3" name="Net-LAN"/>
    </networks>
  </topology>
</lab>"""

SAMPLE_SHARED_SEGMENT_UNL = """<?xml version="1.0" encoding="UTF-8"?>
<lab name="Shared Broadcast Domain">
  <topology>
    <nodes>
      <node id="1" name="R1" template="vios" left="100" top="100">
        <interface id="0" name="Gi0/0" network_id="10"/>
      </node>
      <node id="2" name="R2" template="vios" left="200" top="200">
        <interface id="0" name="Gi0/0" network_id="10"/>
      </node>
      <node id="3" name="R3" template="vios" left="300" top="300">
        <interface id="0" name="Gi0/0" network_id="10"/>
      </node>
    </nodes>
    <networks>
      <network id="10" name="Shared-LAN" type="bridge"/>
    </networks>
  </topology>
</lab>"""


# --- Unit Tests: Parser Core ---

def test_1_parse_valid_single_router():
    """Test parsing a single router UNL file."""
    res = PNETLabParser.parse(SAMPLE_1_ROUTER_UNL)
    assert res.node_count == 1
    assert len(res.topology.devices) == 1
    dev = res.topology.devices[0]
    assert dev.id == "1"
    assert dev.hostname == "R1"
    assert dev.device_role == DeviceRole.ROUTER
    assert dev.vendor == "Cisco"
    assert dev.position.x == 150.0
    assert dev.position.y == 200.0
    assert len(dev.interfaces) == 2
    assert dev.metadata.get("ram_mb") == "1024"
    assert dev.metadata.get("cpu_cores") == "2"


def test_2_parse_point_to_point_routers():
    """Test 2 routers connected point-to-point via network_id=1."""
    res = PNETLabParser.parse(SAMPLE_P2P_ROUTERS_UNL)
    assert res.node_count == 2
    assert res.connection_count == 1
    conn = res.topology.connections[0]
    assert conn.source_device_id == "1"
    assert conn.source_interface == "Gi0/0"
    assert conn.destination_device_id == "2"
    assert conn.destination_interface == "Gi0/0"
    assert conn.confidence_score == 1.0


def test_3_parse_router_to_switch():
    """Test router to switch template mapping and interconnection."""
    res = PNETLabParser.parse(SAMPLE_ROUTER_SWITCH_UNL)
    assert res.node_count == 2
    dev_map = {d.id: d for d in res.topology.devices}
    assert dev_map["1"].device_role == DeviceRole.ROUTER
    assert dev_map["2"].device_role == DeviceRole.SWITCH_L2
    assert res.connection_count == 1


def test_4_parse_multi_device_topology():
    """Test multi-device topology with routers, switches, firewalls, hosts, servers."""
    res = PNETLabParser.parse(SAMPLE_MULTI_DEVICE_UNL)
    assert res.node_count == 5
    role_map = {d.hostname: d.device_role for d in res.topology.devices}
    assert role_map["R1"] == DeviceRole.ROUTER
    assert role_map["SW1"] == DeviceRole.SWITCH_L2
    assert role_map["FW1"] == DeviceRole.FIREWALL
    assert role_map["PC1"] == DeviceRole.PC_HOST
    assert role_map["SRV1"] == DeviceRole.SERVER


def test_5_parse_shared_network_segment():
    """Test shared network segment with 3 nodes connected to network_id=10."""
    res = PNETLabParser.parse(SAMPLE_SHARED_SEGMENT_UNL)
    # 3 nodes in pairwise mesh = 3*2/2 = 3 links
    assert res.connection_count == 3
    for c in res.topology.connections:
        assert c.metadata.get("shared_segment") is True
        assert c.metadata.get("total_endpoints") == 3
    assert any("Shared network segment detected" in w for w in res.warnings)


def test_6_parse_coordinates_left_top_and_xy():
    """Test coordinate parsing from both left/top and x/y attributes."""
    xml = """<lab name="Coords"><topology><nodes>
      <node id="1" name="N1" template="vios" left="123.5" top="456.7"/>
      <node id="2" name="N2" template="vios" x="789" y="101"/>
    </nodes></topology></lab>"""
    res = PNETLabParser.parse(xml)
    assert res.topology.devices[0].position.x == 123.5
    assert res.topology.devices[0].position.y == 456.7
    assert res.topology.devices[1].position.x == 789.0
    assert res.topology.devices[1].position.y == 101.0


def test_7_parse_unknown_template():
    """Test unmapped template defaults to UNKNOWN with a clear warning."""
    xml = """<lab name="Custom"><topology><nodes>
      <node id="1" name="CustomBox" template="proprietary_sdwan_v9"/>
    </nodes></topology></lab>"""
    res = PNETLabParser.parse(xml)
    dev = res.topology.devices[0]
    assert dev.device_role == DeviceRole.UNKNOWN
    assert any("Unrecognized node template" in w for w in res.warnings)


def test_8_missing_node_id_or_name():
    """Test graceful handling of missing node ID and name attributes."""
    xml = """<lab name="MissingAttrs"><topology><nodes>
      <node template="vios"/>
    </nodes></topology></lab>"""
    res = PNETLabParser.parse(xml)
    assert len(res.topology.devices) == 1
    dev = res.topology.devices[0]
    assert dev.id.startswith("node_")
    assert dev.hostname.startswith("Node-")
    assert len(res.warnings) > 0


def test_9_malformed_xml_syntax():
    """Test malformed XML raises descriptive ValueError."""
    bad_xml = "<lab><topology><unclosed_tag>"
    with pytest.raises(ValueError) as exc:
        PNETLabParser.parse(bad_xml)
    assert "Invalid XML syntax" in str(exc.value)


def test_10_xxe_and_entity_attack_prevention():
    """Test rejection of XML containing entity declarations (XXE / Billion Laughs)."""
    malicious_xml = """<?xml version="1.0"?>
    <!DOCTYPE lolz [
      <!ENTITY lol "lol">
      <!ENTITY lol2 "&lol;&lol;&lol;&lol;">
    ]>
    <lab><topology/></lab>"""
    with pytest.raises(ValueError) as exc:
        PNETLabParser.parse(malicious_xml)
    assert "prohibited for security" in str(exc.value)


def test_11_oversized_xml_rejected():
    """Test rejection of XML exceeding size limit."""
    large_xml = "<lab><topology>" + (" " * (MAX_XML_SIZE_BYTES + 100)) + "</topology></lab>"
    with pytest.raises(ValueError) as exc:
        PNETLabParser.parse(large_xml)
    assert "exceeds maximum allowed limit" in str(exc.value)


def test_12_dangling_interface_warning():
    """Test warning emitted for dangling network interface without a peer."""
    xml = """<lab name="Dangling"><topology>
      <nodes>
        <node id="1" name="R1" template="vios">
          <interface id="0" name="Gi0/0" network_id="99"/>
        </node>
      </nodes>
      <networks><network id="99" name="Unconnected-Net"/></networks>
    </topology></lab>"""
    res = PNETLabParser.parse(xml)
    assert len(res.topology.connections) == 0
    assert any("Dangling network segment" in w for w in res.warnings)


def test_13_unsupported_xml_sections_reported():
    """Test unsupported XML sections (e.g. textobjects) recorded in unsupported_features."""
    xml = """<lab name="Annotated"><topology>
      <nodes><node id="1" name="R1" template="vios"/></nodes>
      <textobjects><text>OSPF Area 0</text></textobjects>
      <pictures><pic src="logo.png"/></pictures>
    </topology></lab>"""
    res = PNETLabParser.parse(xml)
    assert len(res.unsupported_features) >= 2


# --- Integration Tests: API Import Endpoint ---

def test_14_import_endpoint_success(client):
    """Test full import flow via POST /api/projects/{p_id}/uploads/{u_id}/import."""
    # 1. Create a project
    proj_resp = client.post("/api/projects", json={"name": "PNETLab Test Project"})
    assert proj_resp.status_code == 201
    proj_id = proj_resp.json()["id"]

    # 2. Upload UNL file
    files = {"file": ("enterprise.unl", io.BytesIO(SAMPLE_MULTI_DEVICE_UNL.encode("utf-8")), "application/xml")}
    upload_resp = client.post(f"/api/projects/{proj_id}/uploads", files=files)
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    # 3. Import UNL
    import_resp = client.post(f"/api/projects/{proj_id}/uploads/{upload_id}/import")
    assert import_resp.status_code == 200
    data = import_resp.json()
    assert data["status"] in ["success", "warning"]
    assert data["project_id"] == proj_id
    assert data["upload_id"] == upload_id
    assert data["device_count"] == 5
    assert data["connection_count"] >= 3
    assert data["validation_result"]["is_valid"] is True


def test_15_import_updates_project_in_database(client):
    """Verify that importing updates the project record in the database."""
    proj_resp = client.post("/api/projects", json={"name": "DB Update Test"})
    proj_id = proj_resp.json()["id"]

    files = {"file": ("p2p.unl", io.BytesIO(SAMPLE_P2P_ROUTERS_UNL.encode("utf-8")), "application/xml")}
    upload_resp = client.post(f"/api/projects/{proj_id}/uploads", files=files)
    upload_id = upload_resp.json()["id"]

    client.post(f"/api/projects/{proj_id}/uploads/{upload_id}/import")

    # Fetch updated project
    get_resp = client.get(f"/api/projects/{proj_id}")
    assert get_resp.status_code == 200
    proj_data = get_resp.json()
    assert proj_data["device_count"] == 2
    assert proj_data["connection_count"] == 1
    assert proj_data["topology_type"] == "pnetlab"
    assert proj_data["status"] == "recognized"
    assert proj_data["topology_data"] is not None
    assert len(proj_data["topology_data"]["devices"]) == 2


def test_16_import_non_unl_file_rejected(client):
    """Verify that attempting to import a non-.unl file returns 400 Bad Request."""
    proj_resp = client.post("/api/projects", json={"name": "Reject Non-UNL"})
    proj_id = proj_resp.json()["id"]

    # 1x1 transparent PNG
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00\x02"
        b"\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    files = {"file": ("topology.png", io.BytesIO(png_bytes), "image/png")}
    upload_resp = client.post(f"/api/projects/{proj_id}/uploads", files=files)
    upload_id = upload_resp.json()["id"]

    import_resp = client.post(f"/api/projects/{proj_id}/uploads/{upload_id}/import")
    assert import_resp.status_code == 400
    assert "Only .unl files are supported" in import_resp.json()["detail"]


def test_17_import_cross_project_protection(client):
    """Verify that attempting to import an upload from Project A into Project B returns 400."""
    p1 = client.post("/api/projects", json={"name": "Project A"}).json()["id"]
    p2 = client.post("/api/projects", json={"name": "Project B"}).json()["id"]

    files = {"file": ("test.unl", io.BytesIO(SAMPLE_1_ROUTER_UNL.encode("utf-8")), "application/xml")}
    u1 = client.post(f"/api/projects/{p1}/uploads", files=files).json()["id"]

    # Try importing u1 into p2
    import_resp = client.post(f"/api/projects/{p2}/uploads/{u1}/import")
    assert import_resp.status_code == 400
    assert "does not belong to project" in import_resp.json()["detail"]


def test_18_import_nonexistent_project_or_upload_404(client):
    """Verify 404 responses for nonexistent project or upload IDs."""
    # Nonexistent project
    resp = client.post("/api/projects/nonexistent-id/uploads/fake-upload/import")
    assert resp.status_code == 404

    # Create real project, nonexistent upload
    p_id = client.post("/api/projects", json={"name": "Real Project"}).json()["id"]
    resp2 = client.post(f"/api/projects/{p_id}/uploads/nonexistent-upload/import")
    assert resp2.status_code == 404


def test_19_import_overwrite_protection(client):
    """Verify that overwrite=False returns 409 Conflict if project already has devices."""
    proj = client.post("/api/projects", json={"name": "Overwrite Test"}).json()
    p_id = proj["id"]

    files1 = {"file": ("lab1.unl", io.BytesIO(SAMPLE_1_ROUTER_UNL.encode("utf-8")), "application/xml")}
    u1 = client.post(f"/api/projects/{p_id}/uploads", files=files1).json()["id"]

    # First import succeeds
    client.post(f"/api/projects/{p_id}/uploads/{u1}/import")

    # Second upload
    files2 = {"file": ("lab2.unl", io.BytesIO(SAMPLE_P2P_ROUTERS_UNL.encode("utf-8")), "application/xml")}
    u2 = client.post(f"/api/projects/{p_id}/uploads", files=files2).json()["id"]

    # Import without overwrite -> 409 Conflict
    conflict_resp = client.post(f"/api/projects/{p_id}/uploads/{u2}/import?overwrite=false")
    assert conflict_resp.status_code == 409
    assert "already contains topology data" in conflict_resp.json()["detail"]

    # Import with overwrite -> succeeds
    overwrite_resp = client.post(f"/api/projects/{p_id}/uploads/{u2}/import?overwrite=true")
    assert overwrite_resp.status_code == 200
    assert overwrite_resp.json()["device_count"] == 2


def test_20_import_runs_topology_validator(client):
    """Verify that imported topology is deterministically validated by TopologyValidator."""
    p_id = client.post("/api/projects", json={"name": "Validation Engine Test"}).json()["id"]
    files = {"file": ("shared.unl", io.BytesIO(SAMPLE_SHARED_SEGMENT_UNL.encode("utf-8")), "application/xml")}
    u_id = client.post(f"/api/projects/{p_id}/uploads", files=files).json()["id"]

    resp = client.post(f"/api/projects/{p_id}/uploads/{u_id}/import")
    assert resp.status_code == 200
    val_res = resp.json()["validation_result"]
    assert "is_valid" in val_res
    assert "total_errors" in val_res
    assert "total_warnings" in val_res
    assert "issues" in val_res

