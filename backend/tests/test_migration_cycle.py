"""The destructive rehearsal must reject missing consent before any connection."""

import pytest

from app.db import verify_cycle


def test_test_schema_reset_requires_explicit_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_target_load(_: str) -> None:
        pytest.fail("A denied reset must not load any database target.")

    monkeypatch.setattr(verify_cycle, "load_target", unexpected_target_load)
    with pytest.raises(ValueError, match="explicit opt-in"):
        verify_cycle.verify_test_migration_cycle(allow_test_schema_reset=False)
