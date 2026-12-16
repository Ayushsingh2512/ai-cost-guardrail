import logging

import pytest
from fastapi import HTTPException

from app.content_secrets import apply_secret_mode, install_log_scrubber, scrub
from app.safety import safe_sentry_event


@pytest.mark.parametrize(
    "value",
    [
        "AIza" + "b" * 35,
        "Bearer " + "abc123" * 6,
        "postgresql+psycopg://login:dummyvalue@localhost/db",
        "-----BEGIN PRIVATE KEY-----\nfake key material\n-----END PRIVATE KEY-----",
        "eyJhbGc.a".replace(".a", ".eyJzdWI.") + "a" * 20,
        "AKIA" + "1" * 16,
        "aws_secret_access_key=" + "Ab" * 20,
    ],
)
def test_recognized_credentials(value):
    assert scrub(value) == "[REDACTED]"


@pytest.mark.parametrize(
    "value", ["Bearer Bonds", "AKIA", "password reset", "[key]", "192.0.2.1"]
)
def test_near_misses_are_unchanged(value):
    assert scrub(value) == value


def test_modes_and_log_boundary(caplog):
    value = "AIza" + "a" * 35
    original = logging.getLogRecordFactory()
    try:
        install_log_scrubber(())
        assert apply_secret_mode(value, "off", stage="prompt") == value
        assert apply_secret_mode(value, "log_only", stage="context") == value
        assert apply_secret_mode(value, "redact", stage="response") == "[REDACTED]"
        with pytest.raises(HTTPException, match="credential pattern") as error:
            apply_secret_mode(value, "block", stage="prompt")
        assert error.value.status_code == 400
        try:
            raise ValueError(value)
        except ValueError:
            logging.getLogger(__name__).exception("while processing %s", value)
        assert value not in caplog.text
        assert "[REDACTED]" in caplog.text
    finally:
        logging.setLogRecordFactory(original)


def test_sentry_only_accepts_gateway_failure_events():
    assert safe_sentry_event({"message": "arbitrary provider detail"}, {}) is None
    message = "Gateway failure " + "a" * 36
    assert safe_sentry_event(
        {"message": message, "request": {"body": "customer payload"}}, {}
    ) == {"message": message}
