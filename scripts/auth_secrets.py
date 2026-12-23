"""Add missing private development/test authentication keys without rotating existing keys."""

import base64
import json
import os
import re
import secrets
import tempfile
from pathlib import Path

SECRET_NAMES = (
    "JWT_SECRET",
    "MAIL_ENCRYPTION_KEY",
    "TEST_JWT_SECRET",
    "TEST_MAIL_ENCRYPTION_KEY",
    "DOCUMENT_ENCRYPTION_KEY",
    "TEST_DOCUMENT_ENCRYPTION_KEY",
)


def _private_write(path: Path, content: str) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".auth-",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def prepare_auth_secrets(root: Path) -> None:
    """Preserve configured values and append only missing names to this project's .env."""
    env_path = root / ".env"
    if not env_path.is_file():
        raise RuntimeError("Generate the project database settings before authentication keys.")
    local = root / ".local"
    local.mkdir(exist_ok=True, mode=0o700)
    metadata = local / "auth-secrets.json"
    saved: dict[str, str] = {}
    if metadata.exists():
        try:
            loaded: object = json.loads(metadata.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict) or any(
                key not in SECRET_NAMES or not isinstance(value, str) or not value
                for key, value in loaded.items()
            ):
                raise ValueError
            saved = loaded
        except (ValueError, TypeError, OSError):
            raise RuntimeError(
                "Private authentication key metadata needs inspection; no keys rotated."
            ) from None
    existing = env_path.read_text(encoding="utf-8")
    additions: list[str] = []
    for name in SECRET_NAMES:
        matches = re.findall(
            rf"^[ \t]*(?:export[ \t]+)?{name}[ \t]*=[ \t]*(.*)$", existing, re.MULTILINE
        )
        if matches:
            if len(matches) != 1 or not matches[0].strip() or matches[0].strip() in {"''", '""'}:
                raise RuntimeError(
                    f"{name} must have one nonempty configured value; no keys rotated."
                )
            continue
        if name not in saved:
            saved[name] = (
                base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
                if "ENCRYPTION" in name
                else secrets.token_urlsafe(64)
            )
        additions.append(f"{name}={saved[name]}\n")
    if additions:
        # Persist generated material first so an interrupted .env write can safely resume.
        _private_write(metadata, json.dumps(saved, indent=2) + "\n")
        _private_write(
            env_path,
            existing.rstrip("\r\n")
            + "\n\n# Private authentication/document keys (development and isolated test)\n"
            + "".join(additions),
        )


if __name__ == "__main__":
    prepare_auth_secrets(Path(__file__).resolve().parents[1])
    print("Private authentication settings are present; existing keys were preserved.")
