import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_COOKIE_VALUE = re.compile(
    r"(?P<prefix>\b(?:set-cookie|cookie)\s*[:=]\s*)[^\r\n]+",
    re.IGNORECASE,
)
_AUTHORIZATION_VALUE = re.compile(
    r"(?P<prefix>\b(?:proxy-)?authorization\s*[:=]\s*)"
    r"(?:(?:bearer|basic)\s+)?(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;]+)",
    re.IGNORECASE,
)
_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?P<prefix>[\"']?(?:"
    r"password|passwd|pwd|credential|credentials|secret(?:[_-]?key)?|token|"
    r"access[_-]?(?:token|key)|refresh[_-]?(?:token|key)|id[_-]?token|"
    r"csrf[_-]?token|auth[_-]?token|api[_-]?key|x[_-]?api[_-]?key|"
    r"client[_-]?secret|private[_-]?key|signing[_-]?key|"
    r"session(?:[_-]?(?:id|token))?|database[_-]?url|connection[_-]?string|"
    r"dsn|(?:proxy[_-]?)?authorization|(?:set[_-]?)?cookie"
    r")[\"']?\s*[:=]\s*)"
    r"(?:\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|[^\s,;]+)",
    re.IGNORECASE,
)
_REDACTED = "[REDACTED]"


def _redact_sensitive_values(message: str) -> str:
    message = _COOKIE_VALUE.sub(lambda match: match.group("prefix") + _REDACTED, message)
    message = _AUTHORIZATION_VALUE.sub(
        lambda match: match.group("prefix") + _REDACTED,
        message,
    )
    return _SENSITIVE_ASSIGNMENT.sub(
        lambda match: match.group("prefix") + _REDACTED,
        message,
    )


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact_sensitive_values(record.getMessage()),
        }
        event = getattr(record, "event", None)
        if event is not None:
            payload["event"] = event
        error_type = getattr(record, "error_type", None)
        if error_type is not None:
            payload["error_type"] = error_type
        return json.dumps(payload)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
