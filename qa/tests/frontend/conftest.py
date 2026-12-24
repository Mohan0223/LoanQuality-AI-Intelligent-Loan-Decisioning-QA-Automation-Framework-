"""Real browser/HTTP fixtures with explicitly guarded test-only cleanup."""

import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fixtures.loan_cleanup import delete_owned_loans

ROOT = Path(__file__).resolve().parents[3]
ORIGIN = "http://127.0.0.1:5173"


@dataclass(frozen=True)
class SyntheticAccount:
    email: str
    full_name: str


class UITarget:
    def __init__(self, connection, client, mailbox):
        self.connection = connection
        self.client = client
        self.mailbox = mailbox
        self.base_url = ORIGIN
        self.accounts = []

    def new_account(self):
        identifier = uuid4().hex
        account = SyntheticAccount(
            f"qa.browser.{identifier}@example.test", f"Synthetic browser {identifier[:8]}"
        )
        self.accounts.append(account)
        return account

    def token(self, account, purpose):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            for path in sorted(
                self.mailbox.glob("*.eml"), key=lambda item: item.stat().st_mtime_ns, reverse=True
            ):
                message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
                if str(message["To"]) != account.email:
                    continue
                body = message.get_body(preferencelist=("plain",))
                lines = str(body.get_content()).splitlines() if body else []
                if f"Purpose: {purpose}" in lines:
                    for line in lines:
                        if line.startswith("Token: "):
                            return line.removeprefix("Token: ").strip()
            time.sleep(0.05)
        pytest.fail("The synthetic browser notification was not captured.", pytrace=False)

    def promote_owned_account(self, account, role_code="ADMINISTRATOR"):
        if role_code not in {"ADMINISTRATOR", "LOAN_OFFICER", "RISK_ANALYST"}:
            pytest.fail("Unsupported isolated fixture role.", pytrace=False)
        identity = self.connection.execute(
            "SELECT current_database(),current_user,host(inet_server_addr()),inet_server_port()"
        ).fetchone()
        if identity != ("loanquality_test", "loanquality_test", "127.0.0.1", 55432):
            pytest.fail("Fixture role configuration refused a different target.", pytrace=False)
        user = self.connection.execute(
            "SELECT id FROM users WHERE email = %s", (account.email,)
        ).fetchone()
        if user is None or account not in self.accounts:
            pytest.fail(
                "Only this fixture's generated account can receive a fixture role.", pytrace=False
            )
        role = self.connection.execute(
            "SELECT id FROM roles WHERE code = %s", (role_code,)
        ).fetchone()
        assert role is not None
        self.connection.execute("DELETE FROM user_roles WHERE user_id = %s", (user[0],))
        self.connection.execute(
            "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)", (user[0], role[0])
        )
        self.connection.commit()

    def cleanup(self):
        version = self.client.get("/api/v1/system/version")
        if version.status_code != 200 or version.json()["data"]["environment"] != "test":
            pytest.fail(
                "The API identity changed; browser fixture cleanup was refused.", pytrace=False
            )
        identity = self.connection.execute(
            "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
        ).fetchone()
        if identity != ("loanquality_test", "loanquality_test", "127.0.0.1", 55432):
            pytest.fail("The cleanup database identity changed.", pytrace=False)
        emails = [account.email for account in self.accounts]
        if not emails:
            return
        rows = self.connection.execute(
            "SELECT id, email FROM users WHERE email = ANY(%s)", (emails,)
        ).fetchall()
        identifiers = [row[0] for row in rows]
        if identifiers:
            delete_owned_loans(self.connection, identifiers)
            self.connection.execute(
                "DELETE FROM audit_logs WHERE actor_id = ANY(%s) OR target_id = ANY(%s) "
                "OR target_id IN (SELECT id FROM session_families WHERE user_id = ANY(%s))",
                (identifiers, identifiers, identifiers),
            )
            self.connection.execute(
                "DELETE FROM notifications WHERE user_id = ANY(%s)", (identifiers,)
            )
            self.connection.execute(
                "DELETE FROM account_tokens WHERE user_id = ANY(%s)", (identifiers,)
            )
            self.connection.execute(
                "DELETE FROM refresh_tokens WHERE token_family_id IN "
                "(SELECT id FROM session_families WHERE user_id = ANY(%s))",
                (identifiers,),
            )
            self.connection.execute(
                "DELETE FROM session_families WHERE user_id = ANY(%s)", (identifiers,)
            )
            self.connection.execute(
                "DELETE FROM user_roles WHERE user_id = ANY(%s)", (identifiers,)
            )
            self.connection.execute(
                "DELETE FROM users WHERE id = ANY(%s) AND email = ANY(%s)", (identifiers, emails)
            )
            self.connection.commit()
        # Independent journeys share loopback, but are not a single caller's
        # login load test. Reset only this runner's ephemeral-key login/IP bucket
        # after the live API/DB guards above. Identity counters and all limits
        # remain intact within a case; external/persisted scopes are untouched.
        if os.environ.get("QA_OWNS_TEST_AUTH_SCOPE") == "1":
            run_secret = os.environ.get("TEST_JWT_SECRET")
            if not run_secret or len(run_secret) < 43:
                pytest.fail("The owned browser test scope is missing.", pytrace=False)
            for action in (
                "login",
                "register",
                "verify_email",
                "resend_verification",
                "forgot_password",
                "refresh",
                "reset_password",
            ):
                bucket_input = f"rate-limit\x00{action}:ip\x00127.0.0.1".encode()
                owned_bucket = hmac.new(
                    run_secret.encode(), bucket_input, hashlib.sha256
                ).hexdigest()
                self.connection.execute(
                    "DELETE FROM auth_rate_limits WHERE bucket_key = %s", (owned_bucket,)
                )
            self.connection.commit()
        for path in self.mailbox.glob("*.eml"):
            message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
            if str(message["To"]) in emails and path.parent.resolve() == self.mailbox:
                path.unlink(missing_ok=True)


@pytest.fixture
def ui_target(database_connection):
    if (
        os.environ.get("PLAYWRIGHT_BASE_URL") != ORIGIN
        or os.environ.get("API_BASE_URL") != "http://127.0.0.1:8001"
    ):
        pytest.fail(
            "Browser QA requires the owned frontend and isolated test API targets.", pytrace=False
        )
    mailbox = (ROOT / ".local/mail/test").resolve()
    configured = Path(os.environ.get("AUTH_MAILBOX_DIR", str(mailbox))).resolve()
    if configured != mailbox:
        pytest.fail("Browser QA can read only the isolated test mailbox.", pytrace=False)
    with httpx.Client(base_url="http://127.0.0.1:8001", timeout=10) as client:
        version = client.get("/api/v1/system/version")
        if version.status_code != 200 or version.json()["data"]["environment"] != "test":
            pytest.fail("Browser QA requires the test API environment.", pytrace=False)
        target = UITarget(database_connection, client, mailbox)
        try:
            yield target
        finally:
            target.cleanup()
