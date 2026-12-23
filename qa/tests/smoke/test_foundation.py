"""Real HTTP checks for the Phase 1 foundation, independent of backend imports."""

import os

import pytest


@pytest.mark.smoke
@pytest.mark.api
def test_api_is_alive(api_client):
    response = api_client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "alive"
    assert response.headers["x-request-id"] == response.json()["request_id"]


@pytest.mark.smoke
@pytest.mark.api
@pytest.mark.database
def test_readiness_confirms_real_postgresql(api_client):
    response = api_client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["data"] == {"status": "ready", "database": "connected"}


@pytest.mark.smoke
@pytest.mark.api
def test_version_identifies_target(api_client):
    response = api_client.get("/api/v1/system/version")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["app_name"] == "LoanQuality AI"
    assert data["version"] == "0.1.0"
    assert data["environment"] == os.environ.get("API_EXPECTED_ENV", "development")
