"""Tests for /api/projects endpoints."""


def test_create_project_minimal(client):
    """Test creating a project with minimal required fields."""
    payload = {
        "name": "Branch Office Topology",
        "description": "Lab environment for branch topology",
        "topology_type": "manual"
    }
    response = client.post("/api/projects", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Branch Office Topology"
    assert data["description"] == "Lab environment for branch topology"
    assert data["topology_type"] == "manual"
    assert data["status"] == "draft"
    assert data["device_count"] == 0
    assert "id" in data
    assert "created_at" in data


def test_create_project_with_untm_topology(client):
    """Test creating a project with embedded UNTM topology data."""
    payload = {
        "name": "Core Enterprise Backbone",
        "description": "Dual-core router topology with access switches",
        "topology_type": "manual",
        "topology_data": {
            "version": "1.0.0",
            "devices": [
                {"id": "R1", "name": "Core-R1", "device_type": "router"},
                {"id": "R2", "name": "Core-R2", "device_type": "router"},
                {"id": "SW1", "name": "Dist-SW1", "device_type": "switch"}
            ],
            "connections": [
                {
                    "id": "c1",
                    "source_device_id": "R1",
                    "source_interface": "Gi0/0",
                    "target_device_id": "R2",
                    "target_interface": "Gi0/0"
                }
            ]
        }
    }
    response = client.post("/api/projects", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Core Enterprise Backbone"
    assert data["device_count"] == 3
    assert data["connection_count"] == 1


def test_get_projects_list(client):
    """Test retrieving list of projects."""
    # Create two projects
    client.post("/api/projects", json={"name": "Project Alpha", "topology_type": "screenshot"})
    client.post("/api/projects", json={"name": "Project Beta", "topology_type": "pnetlab"})

    response = client.get("/api/projects")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 2


def test_get_project_by_id(client):
    """Test retrieving a single project by its unique ID."""
    create_res = client.post(
        "/api/projects",
        json={"name": "Target Project", "description": "Specific project test"}
    )
    assert create_res.status_code == 201
    created_id = create_res.json()["id"]

    fetch_res = client.get(f"/api/projects/{created_id}")
    assert fetch_res.status_code == 200
    data = fetch_res.json()
    assert data["id"] == created_id
    assert data["name"] == "Target Project"


def test_get_nonexistent_project(client):
    """Test requesting a project that does not exist returns 404."""
    response = client.get("/api/projects/non-existent-uuid-12345")
    assert response.status_code == 404


def test_dashboard_summary(client):
    """Test dashboard summary endpoint aggregates project metrics."""
    client.post("/api/projects", json={
        "name": "Summary Test Manual",
        "topology_type": "manual",
        "topology_data": {"devices": [{"id": "R1"}], "connections": []}
    })
    client.post("/api/projects", json={
        "name": "Summary Test Screenshot",
        "topology_type": "screenshot",
        "topology_data": {"devices": [{"id": "R2"}, {"id": "R3"}], "connections": []}
    })

    response = client.get("/api/projects/summary/dashboard")
    assert response.status_code == 200
    summary = response.json()
    assert summary["total_projects"] >= 2
    assert summary["uploaded_topologies"] >= 1
    assert summary["detected_devices"] >= 3
    assert isinstance(summary["recent_projects"], list)

