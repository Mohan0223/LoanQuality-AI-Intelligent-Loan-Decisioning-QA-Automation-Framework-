"""Structured request logs with an explicit allowlist of safe fields."""

import json
import logging
from datetime import UTC, datetime
from typing import Any


class RedactedJsonFormatter(logging.Formatter):
    """Serialize operational metadata; exclude payloads, headers and exceptions."""

    def format(self, record: logging.LogRecord) -> str:
        event: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        for field in ("request_id", "method", "route", "status_code", "duration_ms"):
            if hasattr(record, field):
                event[field] = getattr(record, field)
        return json.dumps(event, ensure_ascii=True)


def configure_logging() -> logging.Logger:
    """Configure the application logger without changing unrelated server logs."""
    logger = logging.getLogger("loanquality")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(RedactedJsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
