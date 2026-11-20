"""Tests for the /api/health endpoint."""


def test_health_check(client):
    """Verify health-check endpoint returns status 200 and healthy."""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "nac-backend"
    assert "version" in data
    assert data["database"] == "connected"


def test_root_endpoint(client):
    """Verify root endpoint returns basic application metadata."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert "Network Auto-Configurator" in data["name"]

