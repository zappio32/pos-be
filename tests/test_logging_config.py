import json
import logging

import pytest

from pos_api.logging_config import JsonFormatter


@pytest.mark.parametrize(
    ("message", "secret"),
    [
        ("login password=hunter2", "hunter2"),
        ('request {"api_key": "abc123"}', "abc123"),
        ("Authorization: Bearer eyJhbGciOi.test", "eyJhbGciOi.test"),
        ("request {'Authorization': 'Bearer json-token'}", "json-token"),
        ('request {"cookie": "sid=json-session; refresh=json-refresh"}', "json-session"),
        ("Cookie: session_id=s3ss; refresh_token=r3fr", "s3ss; refresh_token=r3fr"),
        ("database_url=postgresql://user:pass@db/app", "postgresql://user:pass@db/app"),
    ],
)
def test_json_formatter_redacts_sensitive_values(message: str, secret: str) -> None:
    record = logging.LogRecord(
        name="security",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )

    formatted = JsonFormatter().format(record)

    assert secret not in formatted
    assert "[REDACTED]" in json.loads(formatted)["message"]


def test_json_formatter_preserves_non_sensitive_message_and_metadata() -> None:
    record = logging.LogRecord(
        name="health",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Database readiness check failed",
        args=(),
        exc_info=None,
    )
    record.event = "database_readiness_failed"
    record.error_type = "OperationalError"

    formatted = JsonFormatter().format(record)
    payload = json.loads(formatted)

    assert payload["message"] == "Database readiness check failed"
    assert payload["event"] == "database_readiness_failed"
    assert payload["error_type"] == "OperationalError"
