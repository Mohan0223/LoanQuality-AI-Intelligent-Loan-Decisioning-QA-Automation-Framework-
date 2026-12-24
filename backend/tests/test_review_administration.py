"""Limited administrative metadata and conditional assignment/grant changes."""

from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from test_authentication import fixture_user
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change
from test_loans import owner as owner
from test_loans import sessions as sessions
from test_review_api import body, path, sign_in
from test_review_persistence import ReviewFixture
from test_review_persistence import review as review

from app.models import (
    Permission,
    ReviewAssignment,
    ReviewOverrideGrant,
    Role,
    RolePermission,
    User,
    UserRole,
)

pytestmark = pytest.mark.anyio

CASES = "/api/v1/reviews/administration/cases"


@pytest.mark.parametrize("role", ["owner", "reviewer", "RISK_ANALYST", "QA_ENGINEER"])
@pytest.mark.parametrize("resource", ["cases", "reviewers"])
async def test_administrative_metadata_requires_admin_and_grant_capability(
    review: ReviewFixture, role: str, resource: str
) -> None:
    await sign_in(review, role)
    url = CASES if resource == "cases" else CASES + f"/{review.command.application_id}/reviewers"
    denied = await review.api.client.get(url)
    assert denied.status_code == 403 and "PRIVATE" not in denied.text
    assert denied.headers["cache-control"] == "no-store"


async def test_admin_cases_are_metadata_only_and_closed_cases_disappear(
    review: ReviewFixture,
) -> None:
    await sign_in(review, "admin")
    reply = await review.api.client.get(
        CASES, params={"application_id": str(review.command.application_id)}
    )
    assert reply.status_code == 200
    row = reply.json()["data"]["items"][0]
    assert set(row) == {
        "application_id",
        "application_number",
        "row_version",
        "reviewer_id",
        "reviewer_name",
        "grant_id",
        "grant_expires_at",
    }
    assert row["grant_id"] == str(review.grant_id)
    assert "PRIVATE" not in reply.text and "financial_profile" not in reply.text
    assert (await review.api.client.get(path(review))).status_code == 403
    await sign_in(review, "reviewer")
    assert (
        await change(
            review.api.client,
            "POST",
            path(review) + "/resolve",
            body(review),
            review.command.expected_version,
        )
    ).status_code == 200
    await sign_in(review, "admin")
    assert (await review.api.client.get(CASES)).json()["data"]["items"] == []
    assert (
        await review.api.client.get(CASES + f"/{review.command.application_id}/reviewers")
    ).status_code == 404


async def test_eligible_directory_excludes_owner_issuer_disabled_unverified_and_wrong_roles(
    review: ReviewFixture,
) -> None:
    owner_id = await sign_in(review, "owner")
    admin_id = await sign_in(review, "admin")
    analyst_id, _ = fixture_user(review.api, "RISK_ANALYST")
    disabled, _ = fixture_user(review.api, "LOAN_OFFICER")
    unverified, _ = fixture_user(review.api, "LOAN_OFFICER")
    fixture_user(review.api, "QA_ENGINEER")
    with review.api.sessions() as session:
        role_id = session.scalars(select(Role.id).where(Role.code == "LOAN_OFFICER")).one()
        for user_id in (owner_id, admin_id):
            session.add(UserRole(user_id=user_id, role_id=role_id))
        disabled_user = session.get(User, disabled)
        unverified_user = session.get(User, unverified)
        assert disabled_user and unverified_user
        disabled_user.is_active = False
        unverified_user.email_verified = False
        session.commit()
    reply = await review.api.client.get(CASES + f"/{review.command.application_id}/reviewers")
    assert reply.status_code == 200
    items = reply.json()["data"]["items"]
    assert len(items) == 2 and str(analyst_id) in {row["id"] for row in items}
    assert not {str(owner_id), str(admin_id), str(disabled), str(unverified)} & {
        row["id"] for row in items
    }
    assert all(set(row) == {"id", "full_name", "email", "roles"} for row in items)


async def test_conditional_assignment_rejects_stale_configuration_and_revokes_previous_grant(
    review: ReviewFixture,
) -> None:
    await sign_in(review, "admin")
    target, _ = fixture_user(review.api, "LOAN_OFFICER")
    with review.api.sessions() as session:
        previous = session.scalars(select(ReviewAssignment.reviewer_id)).one()
    stale = await change(
        review.api.client,
        "PUT",
        path(review) + "/assignment",
        {"reviewer_id": str(target), "replace": True, "expected_reviewer_id": None},
    )
    assert (
        stale.status_code == 409
        and stale.json()["error"]["code"] == "review_configuration_conflict"
    )
    saved = await change(
        review.api.client,
        "PUT",
        path(review) + "/assignment",
        {"reviewer_id": str(target), "replace": True, "expected_reviewer_id": str(previous)},
    )
    assert saved.status_code == 200
    again = await change(
        review.api.client,
        "PUT",
        path(review) + "/assignment",
        {"reviewer_id": str(previous), "replace": True, "expected_reviewer_id": str(previous)},
    )
    assert again.status_code == 409
    with review.api.sessions() as session:
        assignment = session.get(ReviewAssignment, review.command.application_id)
        grant = session.get(ReviewOverrideGrant, review.grant_id)
        assert assignment and assignment.reviewer_id == target
        assert grant and grant.revoked_at is not None


async def test_conditional_grant_reissue_requires_current_grant_identity(
    review: ReviewFixture,
) -> None:
    await sign_in(review, "admin")
    with review.api.sessions() as session:
        reviewer = session.scalars(select(ReviewAssignment.reviewer_id)).one()
    url = path(review) + "/override-grants"
    stale = await change(
        review.api.client, "POST", url, {"reviewer_id": str(reviewer), "expected_grant_id": None}
    )
    assert stale.status_code == 409
    saved = await change(
        review.api.client,
        "POST",
        url,
        {"reviewer_id": str(reviewer), "expected_grant_id": str(review.grant_id)},
    )
    assert saved.status_code == 201
    again = await change(
        review.api.client,
        "POST",
        url,
        {"reviewer_id": str(reviewer), "expected_grant_id": str(review.grant_id)},
    )
    assert again.status_code == 409
    with review.api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewOverrideGrant)) == 2


async def test_eligible_directory_rechecks_read_permission(review: ReviewFixture) -> None:
    await sign_in(review, "admin")
    with review.api.sessions() as session:
        role = session.scalars(select(Role.id).where(Role.code == "LOAN_OFFICER")).one()
        permission = session.scalars(
            select(Permission.id).where(Permission.code == "review:read_assigned")
        ).one()
        session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role, RolePermission.permission_id == permission
            )
        )
        session.commit()
    assert (
        await review.api.client.get(CASES + f"/{review.command.application_id}/reviewers")
    ).json()["data"]["items"] == []


@pytest.mark.parametrize("query", ["page=0", "page_size=101", "application_id=invalid"])
async def test_administrative_case_filters_are_bounded(review: ReviewFixture, query: str) -> None:
    await sign_in(review, "admin")
    assert (await review.api.client.get(CASES + "?" + query)).status_code == 422
    assert (await review.api.client.get(CASES, params={"application_id": str(uuid4())})).json()[
        "data"
    ]["items"] == []
