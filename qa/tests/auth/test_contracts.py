"""Independent live contract checks; structural OpenAPI auditing is not full schema proof."""

from uuid import UUID, uuid4

import pytest
from clients.api import sign_in, write
from fixtures.http import isolated_auth_target as isolated_auth_target

pytestmark = [pytest.mark.api, pytest.mark.contract, pytest.mark.database]


def test_openapi_inventory_references_and_unique_operations(api_client):
    reply = api_client.get("/api/v1/openapi.json")
    assert reply.status_code == 200
    document = reply.json()
    assert document["openapi"].startswith("3.1.")
    operations = [
        (path, method, value)
        for path, item in document["paths"].items()
        for method, value in item.items()
        if method in {"get", "post", "patch", "put", "delete"}
    ]
    assert len(operations) == 65
    ids = [value["operationId"] for _, _, value in operations]
    assert len(ids) == len(set(ids))
    assert ("/api/v1/loans/{application_id}/submit-assessment", "post") in {
        (path, method) for path, method, _ in operations
    }

    def inspect(value):
        if isinstance(value, dict):
            if "$ref" in value:
                reference = value["$ref"]
                assert reference.startswith("#/")
                target = document
                for part in reference[2:].split("/"):
                    target = target[part.replace("~1", "/").replace("~0", "~")]
            for child in value.values():
                inspect(child)
        elif isinstance(value, list):
            for child in value:
                inspect(child)

    inspect(document)


@pytest.mark.parametrize("path", ["/health/live", "/health/ready", "/api/v1/system/version"])
def test_public_envelope_and_request_correlation(api_client, path):
    correlation = "qa-contract-" + uuid4().hex
    reply = api_client.get(path, headers={"X-Request-ID": correlation})
    assert reply.status_code == 200
    assert set(reply.json()) == {"data", "request_id"}
    assert reply.json()["request_id"] == reply.headers["x-request-id"] == correlation
    assert reply.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize("query", ["page=0", "page_size=0", "page_size=101"])
def test_catalog_query_boundaries_have_safe_error_envelopes(isolated_auth_target, query):
    client = sign_in(isolated_auth_target)
    reply = client.get("/api/v1/products?" + query)
    assert reply.status_code == 422
    assert set(reply.json()) == {"error", "request_id"}
    assert reply.headers["x-request-id"] == reply.json()["request_id"]


def test_catalog_pages_are_disjoint_and_total_is_stable(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    pages = [
        client.get(f"/api/v1/products?page={number}&page_size=2").json()["data"]
        for number in (1, 2, 3)
    ]
    assert {page["total"] for page in pages} == {5}
    ids = [item["id"] for page in pages for item in page["items"]]
    assert len(ids) == len(set(ids)) == 5
    assert client.get("/api/v1/products?page=9&page_size=2").json()["data"]["items"] == []


def test_invalid_mutation_is_atomic_and_response_does_not_echo_secrets(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    created = write(client, "POST", "/api/v1/loans", {}, key=uuid4().hex)
    loan = created.json()["data"]
    path = f"/api/v1/loans/{loan['id']}"
    before = client.get(path)
    invalid = write(
        client,
        "PATCH",
        path,
        {"requested_amount": "NaN", "status": "APPROVED"},
        loan["row_version"],
    )
    assert invalid.status_code == 422
    after = client.get(path)
    assert after.json()["data"] == before.json()["data"]
    assert after.headers["etag"] == before.headers["etag"]
    assert "NaN" not in invalid.text and "APPROVED" not in invalid.text
    assert UUID(invalid.json()["request_id"])
