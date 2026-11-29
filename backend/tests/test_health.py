"""Tests for health check endpoints."""

from unittest.mock import patch

from fastapi.testclient import TestClient


def test_root_health(client: TestClient) -> None:
    """GET /health returns application liveness status."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "OpsPilot AI",
        "version": "0.1.0",
    }


def test_v1_health_database_connected(client: TestClient) -> None:
    """GET /api/v1/health returns 200 when database connectivity succeeds."""
    with patch("app.api.v1.health.check_database_connection", return_value=True):
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "OpsPilot AI",
        "version": "0.1.0",
        "database": "connected",
    }


def test_v1_health_database_unavailable(client: TestClient) -> None:
    """GET /api/v1/health returns 503 when database connectivity fails."""
    with patch("app.api.v1.health.check_database_connection", return_value=False):
        response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "application": "OpsPilot AI",
        "version": "0.1.0",
        "database": "unavailable",
    }
