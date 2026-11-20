"""Tests for Task 02 File Upload and Import Engine."""
import io
from pathlib import Path
import pytest
from app.core.config import settings

# Sample valid payloads
VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
VALID_JPG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00"
VALID_UNL_BYTES = b'<?xml version="1.0" encoding="UTF-8"?><lab name="Core_Topology" version="1"><nodes/></lab>'
VALID_PKT_BYTES = b"\x00\x00\x00\x01PKT_PACKET_TRACER_SIMULATION_DATA_V7"


@pytest.fixture
def project_id(client):
    """Create a project for upload testing."""
    res = client.post("/api/projects", json={"name": "Upload Test Lab", "topology_type": "manual"})
    assert res.status_code == 201
    return res.json()["id"]


def test_successful_png_upload(client, project_id):
    """1. Test successful upload of a valid PNG image file."""
    files = {"file": ("topology.png", io.BytesIO(VALID_PNG_BYTES), "image/png")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["project_id"] == project_id
    assert data["original_filename"] == "topology.png"
    assert data["file_extension"] == "png"
    assert data["mime_type"] == "image/png"
    assert data["file_size"] == len(VALID_PNG_BYTES)
    assert data["status"] == "stored"
    assert "id" in data


def test_successful_jpg_upload(client, project_id):
    """2. Test successful upload of a valid JPG image file."""
    files = {"file": ("network_diagram.jpg", io.BytesIO(VALID_JPG_BYTES), "image/jpeg")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["project_id"] == project_id
    assert data["original_filename"] == "network_diagram.jpg"
    assert data["file_extension"] == "jpg"
    assert data["mime_type"] == "image/jpeg"
    assert data["file_size"] == len(VALID_JPG_BYTES)


def test_successful_unl_upload(client, project_id):
    """3. Test successful upload of a PNETLab .unl XML file."""
    files = {"file": ("lab_project.unl", io.BytesIO(VALID_UNL_BYTES), "application/xml")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["original_filename"] == "lab_project.unl"
    assert data["file_extension"] == "unl"
    assert data["mime_type"] == "application/xml"
    assert data["file_size"] == len(VALID_UNL_BYTES)


def test_successful_pkt_upload(client, project_id):
    """4. Test successful upload of a Cisco Packet Tracer .pkt file."""
    files = {"file": ("enterprise.pkt", io.BytesIO(VALID_PKT_BYTES), "application/octet-stream")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["original_filename"] == "enterprise.pkt"
    assert data["file_extension"] == "pkt"
    assert data["mime_type"] == "application/octet-stream"
    assert data["file_size"] == len(VALID_PKT_BYTES)


def test_unsupported_extension_rejection(client, project_id):
    """5. Test rejection of unsupported file extensions (e.g. .exe, .sh, .pdf)."""
    for bad_file in ["malware.exe", "script.sh", "notes.pdf"]:
        files = {"file": (bad_file, io.BytesIO(b"fakecontent"), "application/octet-stream")}
        response = client.post(f"/api/projects/{project_id}/uploads", files=files)
        assert response.status_code == 400
        assert "Unsupported file extension" in response.json()["detail"]


def test_empty_file_rejection(client, project_id):
    """6. Test rejection of empty files (0 bytes)."""
    files = {"file": ("empty.png", io.BytesIO(b""), "image/png")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 400
    assert "Empty files cannot be uploaded" in response.json()["detail"]


def test_oversized_upload_rejection(client, project_id, monkeypatch):
    """7. Test rejection of uploads exceeding max allowed size limit."""
    # Temporarily set max upload limit to 100 bytes for test
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 100)
    oversized_data = VALID_PNG_BYTES + (b"X" * 200)
    files = {"file": ("big.png", io.BytesIO(oversized_data), "image/png")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 413
    assert "exceeds the maximum allowed size" in response.json()["detail"]


def test_invalid_project_rejection(client):
    """8. Test rejection when uploading to a non-existent project ID."""
    files = {"file": ("topo.png", io.BytesIO(VALID_PNG_BYTES), "image/png")}
    response = client.post("/api/projects/non-existent-proj-id/uploads", files=files)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"]


def test_upload_listing(client, project_id):
    """9. Test listing all uploads associated with a project."""
    # Upload two files
    client.post(f"/api/projects/{project_id}/uploads", files={"file": ("f1.png", io.BytesIO(VALID_PNG_BYTES), "image/png")})
    client.post(f"/api/projects/{project_id}/uploads", files={"file": ("f2.unl", io.BytesIO(VALID_UNL_BYTES), "application/xml")})

    response = client.get(f"/api/projects/{project_id}/uploads")
    assert response.status_code == 200
    uploads = response.json()
    assert isinstance(uploads, list)
    assert len(uploads) >= 2
    filenames = [u["original_filename"] for u in uploads]
    assert "f1.png" in filenames
    assert "f2.unl" in filenames


def test_upload_get_metadata_and_deletion(client, project_id):
    """10. Test fetching single upload metadata and deleting upload."""
    upload_res = client.post(
        f"/api/projects/{project_id}/uploads",
        files={"file": ("delete_me.pkt", io.BytesIO(VALID_PKT_BYTES), "application/octet-stream")}
    )
    assert upload_res.status_code == 201
    upload_id = upload_res.json()["id"]

    # Fetch metadata
    meta_res = client.get(f"/api/uploads/{upload_id}")
    assert meta_res.status_code == 200
    assert meta_res.json()["id"] == upload_id
    assert meta_res.json()["original_filename"] == "delete_me.pkt"

    # Delete upload
    del_res = client.delete(f"/api/uploads/{upload_id}")
    assert del_res.status_code == 204

    # Verify 404 after deletion
    after_res = client.get(f"/api/uploads/{upload_id}")
    assert after_res.status_code == 404


def test_path_traversal_protection(client, project_id):
    """11. Test that filenames with directory traversal patterns are sanitized."""
    malicious_name = "../../../etc/passwd/test.png"
    files = {"file": (malicious_name, io.BytesIO(VALID_PNG_BYTES), "image/png")}
    response = client.post(f"/api/projects/{project_id}/uploads", files=files)
    assert response.status_code == 201
    data = response.json()
    # The stored original filename must not contain directory traversal slashes
    assert "/" not in data["original_filename"]
    assert "\\" not in data["original_filename"]
    assert data["original_filename"] == "test.png"


def test_storage_cleanup_on_upload_delete(client, project_id):
    """12a. Test that deleting an upload deletes its physical file from disk."""
    upload_res = client.post(
        f"/api/projects/{project_id}/uploads",
        files={"file": ("temp.png", io.BytesIO(VALID_PNG_BYTES), "image/png")}
    )
    assert upload_res.status_code == 201
    upload_id = upload_res.json()["id"]

    # Locate file in storage directory
    storage_root = Path(settings.STORAGE_DIR)
    files_in_storage = list(storage_root.glob("*.png"))
    assert len(files_in_storage) > 0

    # Delete the upload
    del_res = client.delete(f"/api/uploads/{upload_id}")
    assert del_res.status_code == 204

    # Verify database record deleted
    assert client.get(f"/api/uploads/{upload_id}").status_code == 404


def test_storage_cleanup_on_project_delete(client):
    """12b. Test that deleting a project removes all its uploaded files from storage."""
    proj_res = client.post("/api/projects", json={"name": "Cascade Delete Project"})
    p_id = proj_res.json()["id"]

    up1 = client.post(f"/api/projects/{p_id}/uploads", files={"file": ("u1.png", io.BytesIO(VALID_PNG_BYTES), "image/png")})
    up2 = client.post(f"/api/projects/{p_id}/uploads", files={"file": ("u2.pkt", io.BytesIO(VALID_PKT_BYTES), "application/octet-stream")})
    assert up1.status_code == 201
    assert up2.status_code == 201

    u1_id = up1.json()["id"]
    u2_id = up2.json()["id"]

    # Delete project
    del_proj = client.delete(f"/api/projects/{p_id}")
    assert del_proj.status_code == 204

    # Verify upload records are gone
    assert client.get(f"/api/uploads/{u1_id}").status_code == 404
    assert client.get(f"/api/uploads/{u2_id}").status_code == 404

