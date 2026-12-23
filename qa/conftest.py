"""Independent target configuration: never import the application under test."""

import os

import httpx
import pytest

pytest_plugins = ["fixtures.database", "fixtures.browser"]


@pytest.fixture(scope="session")
def api_client():
    base_url = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000")
    with httpx.Client(base_url=base_url, timeout=8.0) as client:
        yield client
