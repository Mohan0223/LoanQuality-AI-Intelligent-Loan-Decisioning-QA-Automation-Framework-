"""Start the authentication QA API using only the isolated test runtime role.

Run with the backend interpreter. No credentials are accepted on the command line
or displayed, and the development application's keys and database are not used.
"""

import os
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]


def configure_test_environment() -> None:
    values = dotenv_values(ROOT / ".env")
    required = (
        "TEST_RUNTIME_DATABASE_URL",
        "TEST_JWT_SECRET",
        "TEST_MAIL_ENCRYPTION_KEY",
    )
    selected = {name: os.environ.get(name) or values.get(name) for name in required}
    if not all(selected.values()):
        raise ValueError("Test authentication settings are missing; run project setup.")
    parsed = make_url(selected["TEST_RUNTIME_DATABASE_URL"] or "")
    if (
        parsed.drivername not in {"postgresql", "postgresql+psycopg"}
        or parsed.host != "127.0.0.1"
        or parsed.port != 55432
        or parsed.database != "loanquality_test"
        or parsed.username != "loanquality_test_runtime"
        or not parsed.password
        or parsed.query
    ):
        raise ValueError("The QA API requires the allowlisted test runtime target.")
    os.environ["APP_ENV"] = "test"
    os.environ["DATABASE_URL"] = parsed.set(drivername="postgresql+psycopg").render_as_string(False)
    os.environ["JWT_SECRET"] = selected["TEST_JWT_SECRET"] or ""
    os.environ["MAIL_ENCRYPTION_KEY"] = selected["TEST_MAIL_ENCRYPTION_KEY"] or ""
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["ALLOWED_ORIGINS"] = '["http://127.0.0.1:5173","http://localhost:5173"]'


def main() -> None:
    configure_test_environment()
    sys.path.insert(0, str(ROOT / "backend"))
    import uvicorn

    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host="127.0.0.1",
        port=8001,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
