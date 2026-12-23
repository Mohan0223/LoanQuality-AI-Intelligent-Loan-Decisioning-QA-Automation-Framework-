"""Small parameterized PostgreSQL fixtures with caller-owned transaction boundaries."""

from uuid import uuid4


def insert_synthetic_user(connection):
    identifier = uuid4()
    connection.execute(
        "INSERT INTO users (id,email,full_name,password_hash,is_active) VALUES (%s,%s,%s,%s,false)",
        (
            identifier,
            f"qa.transaction.{identifier.hex}@example.test",
            "Synthetic transaction fixture",
            "unusable-test-digest",
        ),
    )
    return identifier
