"""Private per-process synthetic browser credentials, never persistent defaults."""

import secrets

PASSWORD = secrets.token_urlsafe(24) + "!9aA"
NEW_PASSWORD = secrets.token_urlsafe(24) + "!8bB"
