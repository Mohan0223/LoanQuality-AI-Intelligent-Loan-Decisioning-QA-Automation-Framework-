"""Run reviewed migrations only against an explicit guarded local target."""

from alembic import context

import app.models  # noqa: F401 -- register all reviewed model tables
from app.db.base import Base
from app.db.targets import assert_connection_target, load_target, target_engine

config = context.config
arguments = context.get_x_argument(as_dictionary=True)
target = load_target(arguments.get("environment", ""))
target_metadata = Base.metadata


def is_downgrade_command() -> bool:
    options = config.cmd_opts
    command = getattr(options, "cmd", None)
    return bool(command and getattr(command[0], "__name__", "") == "downgrade")


if is_downgrade_command() and (
    target.environment != "test" or arguments.get("allow_test_reset") != "true"
):
    raise ValueError("Downgrade is permitted only for test with -x allow_test_reset=true.")

if context.is_offline_mode():
    # SQL export still requires an explicit target; no URL is written to its output.
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = target_engine(target)
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
            # Identity SELECT starts a SQLAlchemy transaction; end it before Alembic's.
            connection.rollback()
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
