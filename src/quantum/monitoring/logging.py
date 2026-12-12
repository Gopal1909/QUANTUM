"""Structured JSON logs with recursive sensitive-key redaction.

Do not place credentials in free-form messages: structured redaction is not a DLP system.
"""

import json
import logging
from datetime import UTC, datetime

_SENSITIVE = {"api_key", "apikey", "password", "secret", "token", "authorization", "access_token"}


def _redact(value):
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if str(key).lower() in _SENSITIVE else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "event": record.getMessage(),
                "context": _redact(getattr(record, "context", {})),
            },
            allow_nan=False,
            default=str,
        )
