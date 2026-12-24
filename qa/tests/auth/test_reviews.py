"""Independent live HTTP/SQL review journey; no application source imports."""

from contextlib import ExitStack
from uuid import uuid4

import pytest
from clients.api import ready, sign_in, write
from fixtures.http import assert_status, isolated_http_target
from fixtures.kyc import set_provider_scenario

pytestmark = [pytest.mark.api, pytest.mark.database]


@pytest.mark.parametrize("cancelled", [False, True])
def test_independent_request_delivery_owner_privacy_and_closed_state(
    database_connection, cancelled
):
    with ExitStack() as stack:
        officer_target = stack.enter_context(isolated_http_target(database_connection))
        admin_target = stack.enter_context(isolated_http_target(database_connection))
        stranger_target = stack.enter_context(isolated_http_target(database_connection))
        owner_target = stack.enter_context(isolated_http_target(database_connection))
        officer = sign_in(officer_target)
        officer_id = configure_synthetic_role(database_connection, officer_target, "LOAN_OFFICER")
        admin = sign_in(admin_target)
        configure_synthetic_role(database_connection, admin_target, "ADMINISTRATOR")
        stranger = sign_in(stranger_target)
        owner, loan_path, loan = ready(owner_target)
        set_provider_scenario(
            database_connection,
            loan["id"],
            owner_target[1],
            "SUCCESS",
            "CREDIT",
            {"verified_credit_score": 650},
        )
        submitted = write(
            owner,
            "POST",
            loan_path + "/submit-assessment",
            {"accepted_demo_terms": True},
            loan["row_version"],
            uuid4().hex,
        )
        assert_status(submitted, 200)
        version = submitted.json()["data"]["row_version"]
        review = "/api/v1/reviews/" + loan["id"]
        assert_status(
            write(
                admin,
                "PUT",
                review + "/assignment",
                {"reviewer_id": officer_id, "expected_reviewer_id": None},
            ),
            200,
        )
        recorded = write(
            officer,
            "POST",
            review + "/events",
            {
                "kind": "EVIDENCE_REQUEST",
                "internal_text": "PRIVATE synthetic staff-only reasoning.",
                "requested_document_type": "INCOME_PROOF",
            },
            version,
        )
        assert_status(recorded, 201)
        version += 1
        event_id = recorded.json()["data"]["event"]["id"]
        payload = {
            "source_event_id": event_id,
            "public_instruction": "Please provide a current synthetic income document.",
        }
        request_path = review + "/evidence-requests"
        assert_status(write(officer, "POST", request_path, payload, version - 1), 409)
        published = write(officer, "POST", request_path, payload, version)
        assert_status(published, 201)
        version += 1
        request = published.json()["data"]["request"]
        assert set(request) == {
            "id",
            "document_type",
            "public_instruction",
            "status",
            "created_at",
            "expires_at",
            "cancelled_at",
        }
        assert request["status"] == "OPEN"
        assert published.headers["etag"] == f'"{version}"'
        assert_status(write(officer, "POST", request_path, payload, version), 409)
        public_path = loan_path + "/evidence-requests"
        assert_status(stranger.get(public_path), 404)
        assert_status(admin.get(request_path), 403)
        read = owner.get(public_path)
        assert_status(read, 200)
        assert read.headers["cache-control"] == "no-store"
        assert read.json()["data"]["items"] == [request]
        assert "PRIVATE" not in read.text and "source_event_id" not in read.text
        note = database_connection.execute(
            "SELECT id,status,payload_encrypted FROM notifications WHERE template=%s "
            "AND dedup_key=%s",
            (
                "REVIEW_EVIDENCE_REQUEST",
                f"review-evidence-request:{request['id']}:"
                + str(
                    database_connection.execute(
                        "SELECT id FROM users WHERE email=%s", (owner_target[1],)
                    ).fetchone()[0]
                ),
            ),
        ).fetchone()
        assert note is not None and note[1:] == ("SENT", None)
        content = (owner_target[2] / f"{note[0]}.eml").read_text()
        assert "PRIVATE" not in content and "Token:" not in content
        assert "Additional synthetic evidence requested" in content
        if cancelled:
            cancellation_path = request_path + "/" + request["id"] + "/cancel"
            result = write(officer, "POST", cancellation_path, {}, version)
            assert_status(result, 200)
            version += 1
            assert_status(write(officer, "POST", cancellation_path, {}, version), 200)
        else:
            assert_status(
                write(
                    owner,
                    "POST",
                    loan_path + "/withdraw",
                    {"reason": "Synthetic request closed with withdrawal"},
                    version,
                ),
                200,
            )
            version += 1
        final = owner.get(public_path)
        assert_status(final, 200)
        assert final.json()["data"]["items"][0]["status"] == (
            "CANCELLED" if cancelled else "CLOSED"
        )
        assert final.headers["etag"] == f'"{version}"'
        kyc = owner.get(f"/api/v1/kyc/{loan['id']}/status")
        assert_status(kyc, 200)
        assert not kyc.json()["data"]["capabilities"]["can_upload"]
        assert not kyc.json()["data"]["capabilities"]["can_verify"]


def configure_synthetic_role(connection, target, role):
    email = target[1]
    assert email.startswith("qa.auth.") and email.endswith("@example.test")
    assert role in {"LOAN_OFFICER", "ADMINISTRATOR"}
    identity = connection.execute(
        "SELECT current_database(),current_user,host(inet_server_addr()),inet_server_port()"
    ).fetchone()
    assert identity == ("loanquality_test", "loanquality_test", "127.0.0.1", 55432)
    row = connection.execute(
        "SELECT id FROM users WHERE email=%s AND full_name=%s",
        (email, "Independent synthetic authentication fixture"),
    ).fetchone()
    assert row is not None
    connection.execute("DELETE FROM user_roles WHERE user_id=%s", (row[0],))
    connection.execute(
        "INSERT INTO user_roles(user_id,role_id) SELECT %s,id FROM roles WHERE code=%s",
        (row[0], role),
    )
    connection.commit()
    return str(row[0])


@pytest.mark.parametrize("outcome", ["APPROVED", "REJECTED"])
def test_independent_assigned_resolution_preserves_evidence_and_excludes_private_notes(
    database_connection, outcome
):
    with ExitStack() as stack:
        # Owner exits first: delete its review references before staff account cleanup.
        officer_target = stack.enter_context(isolated_http_target(database_connection))
        administrator_target = stack.enter_context(isolated_http_target(database_connection))
        owner_target = stack.enter_context(isolated_http_target(database_connection))
        officer = sign_in(officer_target)
        officer_id = configure_synthetic_role(database_connection, officer_target, "LOAN_OFFICER")
        administrator = sign_in(administrator_target)
        configure_synthetic_role(database_connection, administrator_target, "ADMINISTRATOR")
        owner, loan_path, loan = ready(owner_target)
        set_provider_scenario(
            database_connection,
            loan["id"],
            owner_target[1],
            "SUCCESS",
            "CREDIT",
            {"verified_credit_score": 650},
        )
        key = uuid4().hex
        submitted = write(
            owner,
            "POST",
            loan_path + "/submit-assessment",
            {"accepted_demo_terms": True},
            loan["row_version"],
            key,
        )
        assert_status(submitted, 200)
        original = submitted.json()["data"]
        assert original["status"] == "MANUAL_REVIEW" and original["manual_resolution"] is None
        review_path = "/api/v1/reviews/" + loan["id"]
        cases = administrator.get(
            "/api/v1/reviews/administration/cases", params={"application_id": loan["id"]}
        )
        assert_status(cases, 200)
        assert cases.json()["data"]["items"][0]["application_id"] == loan["id"]
        assert "financial_profile" not in cases.text and "internal_text" not in cases.text
        candidates = administrator.get(
            f"/api/v1/reviews/administration/cases/{loan['id']}/reviewers"
        )
        assert_status(candidates, 200)
        assert officer_id in {row["id"] for row in candidates.json()["data"]["items"]}
        assert_status(officer.get(review_path), 404)
        assert_status(
            write(
                administrator,
                "PUT",
                review_path + "/assignment",
                {"reviewer_id": officer_id, "expected_reviewer_id": None},
            ),
            200,
        )
        detail = officer.get(review_path)
        assert_status(detail, 200)
        assert detail.headers["cache-control"] == "no-store"
        assert officer.get("/api/v1/reviews").json()["data"]["total"] == 1
        assert_status(administrator.get(review_path), 403)
        assert_status(owner.get(review_path), 403)
        note = "PRIVATE independent synthetic staff review reason."
        command = {
            "prior_decision_id": detail.json()["data"]["decision"]["id"],
            "policy_id": detail.json()["data"]["policy_id"],
            "outcome": outcome,
            "internal_reason": note,
        }
        revision = original["row_version"]
        assert_status(write(officer, "POST", review_path + "/resolve", command, revision), 403)
        for payload in (
            {"kind": "COMMENT", "internal_text": note},
            {
                "kind": "EVIDENCE_REQUEST",
                "internal_text": note,
                "requested_document_type": "INCOME_PROOF",
            },
            {"kind": "RECOMMENDATION", "internal_text": note, "recommended_outcome": "REJECTED"},
        ):
            recorded = write(officer, "POST", review_path + "/events", payload, revision)
            assert_status(recorded, 201)
            assert_status(write(officer, "POST", review_path + "/events", payload, revision), 409)
            revision = recorded.json()["data"]["row_version"]
        history = officer.get(review_path + "/events", params={"page_size": 2})
        assert_status(history, 200)
        assert history.json()["data"]["total"] == 3 and len(history.json()["data"]["items"]) == 2
        assert_status(owner.get(review_path + "/events"), 403)
        before_resolution = owner.get(loan_path)
        assert before_resolution.json()["data"]["status"] == "MANUAL_REVIEW"
        assert note not in before_resolution.text
        granted = write(
            administrator,
            "POST",
            review_path + "/override-grants",
            {"reviewer_id": officer_id, "hours": 1, "expected_grant_id": None},
        )
        assert_status(granted, 201)
        assert_status(
            write(officer, "POST", review_path + "/resolve", command, original["row_version"]), 409
        )
        resolved = write(officer, "POST", review_path + "/resolve", command, revision)
        assert_status(resolved, 200)
        assert resolved.headers["etag"] == f'"{revision + 1}"' and note not in resolved.text
        public = resolved.json()["data"]["manual_resolution"]
        assert public["outcome"] == outcome
        current = owner.get(loan_path)
        assert_status(current, 200)
        assert current.json()["data"]["status"] == outcome
        assert current.json()["data"]["assessment"]["outcome"] == "MANUAL_REVIEW"
        assert current.json()["data"]["manual_resolution"] == public
        assert note not in current.text and "grant_id" not in current.text
        repeated = write(officer, "POST", review_path + "/resolve", command, revision)
        assert_status(repeated, 409)
        historical = write(
            owner,
            "POST",
            loan_path + "/submit-assessment",
            {"accepted_demo_terms": True},
            loan["row_version"],
            key,
        )
        assert_status(historical, 200)
        assert historical.json()["data"] == original
        stored = database_connection.execute(
            "SELECT d.outcome,r.outcome,r.internal_reason,r.previous_version,r.next_version "
            "FROM loan_decisions d JOIN review_resolutions r ON r.prior_decision_id=d.id "
            "WHERE d.application_id=%s",
            (loan["id"],),
        ).fetchone()
        assert stored == ("MANUAL_REVIEW", outcome, note, revision, revision + 1)
        delivered = database_connection.execute(
            "SELECT status,payload_encrypted FROM notifications WHERE user_id IN "
            "(SELECT user_id FROM applicants WHERE id IN "
            "(SELECT applicant_id FROM loan_applications WHERE id=%s)) "
            "AND template='REVIEW_OUTCOME'",
            (loan["id"],),
        ).fetchone()
        assert delivered == ("SENT", None)
        private_events = database_connection.execute(
            "SELECT kind,internal_text FROM review_events "
            "WHERE application_id=%s ORDER BY next_version",
            (loan["id"],),
        ).fetchall()
        assert private_events == [
            ("COMMENT", note),
            ("EVIDENCE_REQUEST", note),
            ("RECOMMENDATION", note),
        ]
