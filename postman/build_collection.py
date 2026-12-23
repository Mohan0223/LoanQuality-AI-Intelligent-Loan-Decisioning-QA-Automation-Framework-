# ruff: noqa: E501
# JavaScript snippets are preserved as single lines in the editable collection.
"""Generate the reviewed v2.1 collection; runtime private values stay outside source."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
folders = {}


def request(folder, name, method, path, status=200, body=None, tests="", headers=None):
    value = {
        "method": method,
        "header": [{"key": key, "value": item} for key, item in (headers or {}).items()],
        "url": "{{base_url}}" + path,
    }
    if body is not None:
        value["header"].append({"key": "Content-Type", "value": "application/json"})
        value["body"] = {"mode": "raw", "raw": json.dumps(body)}
    script = f'pm.test("Expected status {status}", () => pm.response.to.have.status({status}));\n'
    if status == 204:
        script += 'pm.test("Empty 204 body", () => pm.expect(pm.response.text()).to.eql(""));\n'
    else:
        script += 'pm.test("JSON object response", () => pm.response.to.have.jsonSchema({type:"object"}));\n'
    folders.setdefault(folder, []).append(
        {
            "name": name,
            "request": value,
            "event": [
                {
                    "listen": "test",
                    "script": {"type": "text/javascript", "exec": (script + tests).splitlines()},
                }
            ],
        }
    )


request(
    "System Health",
    "Liveness",
    "GET",
    "/health/live",
    tests='pm.test("Alive", () => pm.expect(pm.response.json().data.status).to.eql("alive"));',
)
request(
    "System Health",
    "Database readiness",
    "GET",
    "/health/ready",
    tests='pm.test("Real database connected", () => pm.expect(pm.response.json().data.database).to.eql("connected"));',
)
request(
    "System Health",
    "Test environment identity",
    "GET",
    "/api/v1/system/version",
    tests='pm.test("Test identity", () => pm.expect(pm.response.json().data.environment).to.eql("test"));',
)
request(
    "Authentication",
    "Anonymous CSRF",
    "GET",
    "/api/v1/auth/csrf",
    tests='pm.environment.set("csrf_token", pm.response.json().data.csrf_token);',
)
request(
    "Authentication",
    "Verified applicant login",
    "POST",
    "/api/v1/auth/login",
    body={"email": "{{test_user_email}}", "password": "{{test_user_password}}"},
    tests='pm.environment.set("csrf_token", pm.response.json().data.csrf_token); pm.environment.set("user_id", pm.response.json().data.user.user_id);',
)
request(
    "Authentication",
    "Current applicant principal",
    "GET",
    "/api/v1/auth/me",
    tests='pm.test("Applicant role", () => pm.expect(pm.response.json().data.roles).to.eql(["APPLICANT"]));',
)
request(
    "Users",
    "Own user",
    "GET",
    "/api/v1/users/{{user_id}}",
    tests='pm.test("Own identity", () => pm.expect(pm.response.json().data.id).to.eql(pm.environment.get("user_id")));',
)
request("Users", "Applicant cannot list all users", "GET", "/api/v1/users", 403)
request(
    "Loan Products",
    "Published catalog",
    "GET",
    "/api/v1/products?page=1&page_size=2",
    tests='pm.test("Bounded page", () => {pm.expect(pm.response.json().data.total).to.eql(5); pm.expect(pm.response.json().data.items).to.have.length(2);});',
)
request("Loan Products", "Reject page below minimum", "GET", "/api/v1/products?page=0", 422)
request(
    "Loan Applications",
    "Create owned draft",
    "POST",
    "/api/v1/loans",
    201,
    {},
    tests='var createdLoan=pm.response.json().data; pm.environment.set("draft_id",createdLoan.id); pm.environment.set("draft_revision",createdLoan.row_version); pm.environment.set("created_data",JSON.stringify(createdLoan));',
    headers={"Idempotency-Key": "{{create_key}}"},
)
request(
    "Loan Applications",
    "Replay draft creation",
    "POST",
    "/api/v1/loans",
    201,
    {},
    tests='pm.test("Same draft replay", () => pm.expect(pm.response.json().data).to.deep.eql(JSON.parse(pm.environment.get("created_data")))); pm.test("Replay header", () => pm.expect(pm.response.headers.get("Idempotent-Replayed")).to.eql("true"));',
    headers={"Idempotency-Key": "{{create_key}}"},
)
request(
    "Loan Applications",
    "Owned draft detail",
    "GET",
    "/api/v1/loans/{{draft_id}}",
    tests='pm.test("Draft remains editable", () => pm.expect(pm.response.json().data.status).to.eql("DRAFT"));',
)
request(
    "Loan Applications",
    "Invalid write has no status privilege",
    "PATCH",
    "/api/v1/loans/{{draft_id}}",
    422,
    {"status": "APPROVED"},
    headers={"If-Match": '"{{draft_revision}}"'},
)
request(
    "Loan Applications",
    "Owned status filter",
    "GET",
    "/api/v1/loans?status=DRAFT&page=1&page_size=2",
    tests='pm.test("Draft filter", () => pm.response.json().data.items.forEach(item => pm.expect(item.status).to.eql("DRAFT")));',
)
request(
    "KYC",
    "Verified synthetic case",
    "GET",
    "/api/v1/kyc/{{application_id}}/status",
    tests='pm.test("Verified fixture evidence", () => pm.expect((pm.response.json().data.case || pm.response.json().data).status).to.eql("VERIFIED"));',
)
request(
    "KYC",
    "Generated document metadata",
    "GET",
    "/api/v1/kyc/{{application_id}}/documents",
    tests='pm.test("Three required generated documents", () => pm.expect(pm.response.json().data.total).to.eql(3));',
)
request(
    "Loan Decisions",
    "Run synthetic assessment",
    "POST",
    "/api/v1/loans/{{application_id}}/submit-assessment",
    200,
    {"accepted_demo_terms": True},
    tests='pm.test("Default mock approval", () => pm.expect(pm.response.json().data.status).to.eql("APPROVED")); pm.environment.set("assessed_data",JSON.stringify(pm.response.json().data));',
    headers={"If-Match": '"{{application_revision}}"', "Idempotency-Key": "{{assessment_key}}"},
)
request(
    "Loan Decisions",
    "Replay frozen assessment",
    "POST",
    "/api/v1/loans/{{application_id}}/submit-assessment",
    200,
    {"accepted_demo_terms": True},
    tests='pm.test("Same frozen assessment", () => pm.expect(pm.response.json().data).to.deep.eql(JSON.parse(pm.environment.get("assessed_data")))); pm.test("Replay header", () => pm.expect(pm.response.headers.get("Idempotent-Replayed")).to.eql("true"));',
    headers={"If-Match": '"{{application_revision}}"', "Idempotency-Key": "{{assessment_key}}"},
)
request(
    "Authentication end",
    "Rotate session",
    "POST",
    "/api/v1/auth/refresh",
    body={},
    tests='pm.environment.set("csrf_token",pm.response.json().data.csrf_token);',
)
request("Authentication end", "Logout first applicant", "POST", "/api/v1/auth/logout", 204, {})
request("Authorization", "Signed-out principal is denied", "GET", "/api/v1/auth/me", 401)
request(
    "Authorization",
    "Second applicant CSRF",
    "GET",
    "/api/v1/auth/csrf",
    tests='pm.environment.set("csrf_token",pm.response.json().data.csrf_token);',
)
request(
    "Authorization",
    "Second applicant login",
    "POST",
    "/api/v1/auth/login",
    body={"email": "{{second_user_email}}", "password": "{{test_user_password}}"},
    tests='pm.environment.set("csrf_token",pm.response.json().data.csrf_token);',
)
request(
    "Authorization",
    "Second owner cannot read assessed loan",
    "GET",
    "/api/v1/loans/{{application_id}}",
    404,
)
request(
    "Authorization",
    "Second owner cannot read KYC",
    "GET",
    "/api/v1/kyc/{{application_id}}/status",
    404,
)
request("Authorization", "Logout second applicant", "POST", "/api/v1/auth/logout", 204, {})

collection = {
    "info": {
        "name": "LoanQuality Phase11 synthetic API journey",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        "description": "Local test target only. Python setup supplies verified synthetic accounts/evidence in memory. Never export runtime credentials, cookie jars or raw Newman summaries.",
    },
    "event": [
        {
            "listen": "prerequest",
            "script": {
                "type": "text/javascript",
                "exec": [
                    'if (pm.environment.get("base_url") !== "http://127.0.0.1:8001") throw new Error("Refused non-test origin");',
                    'pm.request.headers.upsert({key:"Origin",value:"http://127.0.0.1:5173"});',
                    'const csrf=pm.environment.get("csrf_token"); if(csrf) pm.request.headers.upsert({key:"X-CSRF-Token",value:csrf});',
                ],
            },
        },
        {
            "listen": "test",
            "script": {
                "type": "text/javascript",
                "exec": [
                    'pm.test("Functional request budget below 6000ms", () => pm.expect(pm.response.responseTime < 6000).to.eql(true));',
                    'pm.test("Correlation header exists", () => pm.expect(Boolean(pm.response.headers.get("X-Request-ID"))).to.eql(true));',
                    'pm.test("Private password absent", () => pm.expect(!pm.response.text().includes(pm.environment.get("test_user_password"))).to.eql(true));',
                ],
            },
        },
    ],
    "item": [{"name": name, "item": items} for name, items in folders.items()],
}
(ROOT / "phase11.collection.json").write_text(
    json.dumps(collection, indent=2) + "\n", encoding="utf-8"
)
variables = [
    "base_url",
    "test_user_email",
    "test_user_password",
    "second_user_email",
    "csrf_token",
    "application_id",
    "application_revision",
    "create_key",
    "assessment_key",
    "access_token",
    "refresh_token",
    "applicant_id",
    "decision_id",
    "policy_id",
    "workflow_id",
    "workflow_version_id",
    "execution_id",
    "request_id",
]
environment = {
    "name": "LoanQuality isolated test TEMPLATE",
    "values": [
        {
            "key": key,
            "value": "http://127.0.0.1:8001" if key == "base_url" else "",
            "enabled": True,
            "type": "secret" if "token" in key or "password" in key else "default",
        }
        for key in variables
    ],
    "_postman_variable_scope": "environment",
}
(ROOT / "test.environment.json").write_text(
    json.dumps(environment, indent=2) + "\n", encoding="utf-8"
)
print(
    f"Generated {sum(len(items) for items in folders.values())} actual requests in {len(folders)} executable folders."
)
