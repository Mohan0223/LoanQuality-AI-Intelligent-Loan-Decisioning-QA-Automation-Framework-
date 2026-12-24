"""Migration guard tests use synthetic settings, never real credentials."""

from pathlib import Path

import pytest

from app.db import targets


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(targets, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)


@pytest.mark.parametrize("environment", ["", "staging"])
def test_maintenance_requires_supported_explicit_target(environment: str) -> None:
    with pytest.raises(ValueError, match="explicit environment"):
        targets.load_target(environment)


def test_production_requires_database_url() -> None:
    with pytest.raises(ValueError, match="Production migration database URL"):
        targets.load_target("production")


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://owner:fixture@outside.example.test:55432/loanquality_test",
        "postgresql://loanquality_test:fixture@127.0.0.1:5432/loanquality_test",
        "postgresql://loanquality_test:fixture@127.0.0.1:55432/loanquality_dev",
        "postgresql://loanquality_test:fixture@127.0.0.1:55432/loanquality_test?hostaddr=192.0.2.1",
    ],
)
def test_misdirected_test_database_is_rejected(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_DATABASE_URL", url)
    with pytest.raises(ValueError, match="project-local maintenance database") as raised:
        targets.load_target("test")
    assert url not in str(raised.value)


def test_maintenance_secret_is_redacted_in_target_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql://loanquality_test:synthetic-only-secret@127.0.0.1:55432/loanquality_test",
    )
    target = targets.load_target("test")
    assert target.owner_role == "loanquality_test"
    assert "synthetic-only-secret" not in repr(target)
