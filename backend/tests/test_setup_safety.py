"""Check setup retry and configuration guards without touching a real cluster."""

import importlib.metadata
import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


@pytest.fixture
def bootstrap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    script = Path(__file__).resolve().parents[2] / "scripts" / "bootstrap_local.py"
    spec = importlib.util.spec_from_file_location("local_bootstrap_under_test", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "LOCAL", tmp_path / ".local")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    return module


def test_retry_repairs_configuration_after_cluster_initialization(
    bootstrap: ModuleType, tmp_path: Path
) -> None:
    cluster = tmp_path / "cluster"
    cluster.mkdir()
    config = cluster / "postgresql.conf"
    config.write_text("# Existing PostgreSQL configuration\n", encoding="utf-8")
    (cluster / "PG_VERSION").write_text("18\n", encoding="utf-8")
    bootstrap.configure_cluster(cluster)
    bootstrap.configure_cluster(cluster)
    assert config.read_text(encoding="utf-8").count("include = 'loanquality-local.conf'") == 1
    managed = (cluster / "loanquality-local.conf").read_text(encoding="utf-8")
    assert "listen_addresses = '127.0.0.1'" in managed
    assert "port = 55432" in managed


def test_generated_configuration_accepts_only_its_intended_databases(bootstrap: ModuleType) -> None:
    credentials = bootstrap.prepare_settings()
    bootstrap.validate_local_settings(credentials)


def test_external_database_override_is_rejected_before_database_changes(
    bootstrap: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    credentials = bootstrap.prepare_settings()
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://fixture:fixture@outside.example.test/other"
    )
    with pytest.raises(RuntimeError, match="DATABASE_URL must match") as raised:
        bootstrap.validate_local_settings(credentials)
    assert "outside.example.test" not in str(raised.value)
    assert "fixture:fixture" not in str(raised.value)
    assert capsys.readouterr().out == ""


def test_existing_configuration_without_cluster_credentials_is_preserved(
    bootstrap: ModuleType, tmp_path: Path
) -> None:
    env = tmp_path / ".env"
    original = "# Preserve this configuration\n"
    env.write_text(original, encoding="utf-8")
    with pytest.raises(RuntimeError, match="Existing .env found"):
        bootstrap.prepare_settings()
    assert env.read_text(encoding="utf-8") == original
    assert not (tmp_path / ".local" / "postgres-credentials.json").exists()


def test_development_tool_dependencies_are_hash_locked_even_when_preinstalled() -> None:
    """A warm environment must not hide unpinned pip-tools bootstrap dependencies."""
    lock = Path(__file__).resolve().parents[1] / "requirements-dev.txt"
    blocks: dict[str, tuple[str, str]] = {}
    for match in re.finditer(
        r"^([A-Za-z0-9_.-]+)==([^\s\\]+)(.*?)(?=^[A-Za-z0-9_.-]+==|\Z)",
        lock.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    ):
        blocks[canonicalize_name(match.group(1))] = (match.group(2), match.group(3))
    for raw in importlib.metadata.requires("pip-tools") or []:
        requirement = Requirement(raw)
        if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
            continue
        name = canonicalize_name(requirement.name)
        assert name in blocks, f"Unpinned development tool dependency: {name}"
        version, body = blocks[name]
        assert requirement.specifier.contains(version)
        assert "--hash=sha256:" in body
