"""Pattern-based secret handling for gateway text and diagnostics."""

import logging
import re
from typing import Literal

from fastapi import HTTPException

SecretMode = Literal["off", "log_only", "redact", "block"]

_PATTERNS = {
    "private_key": r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----[\s\S]*?(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY-----|\Z)",
    "connection_string": r"\b(?:postgres(?:ql)?(?:\+psycopg(?:2)?)?|mysql|mariadb|mongodb(?:\+srv)?|redis[s]?)://[^\s<>\x22\x27]+|\bhttps?://[^\s:/<>\x22\x27]+:[^\s/@<>\x22\x27]+@[^\s<>\x22\x27]+",
    "bearer": r"(?i:\bbearer[ \t]+)[A-Za-z0-9._~+/=-]{12,}",
    "jwt": r"(?<![\w.-])eyJ[\w-]+\.eyJ[\w-]+\.[\w-]{8,}(?![\w.-])",
    "api_key": r"\b(?:AIza[\w-]{30,}|sk_(?:live|test)_[A-Za-z0-9]{12,}|sk-[A-Za-z0-9_-]{20,}|(?:gh[pousr]_)[A-Za-z0-9]{20,}|github_pat_[\w]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b",
    "assigned_credential": r"(?i:\b(?:api[_-]?key|aws_secret_access_key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*[\x22\x27]?)[A-Za-z0-9_+./~@!%$^=-]{12,}",
}
SECRET_PATTERN = re.compile(
    "|".join(f"(?P<{kind}>{pattern})" for kind, pattern in _PATTERNS.items()),
    re.ASCII,
)
_base_record_factory = logging.getLogRecordFactory()


def scrub(value: str, exact: tuple[str, ...] = ()) -> str:
    for credential in exact:
        if credential:
            value = value.replace(credential, "[REDACTED]")
    return SECRET_PATTERN.sub("[REDACTED]", value)


def apply_secret_mode(value: str, mode: SecretMode, *, stage: str) -> str:
    if mode == "off":
        return value
    kinds = sorted(
        {match.lastgroup or "credential" for match in SECRET_PATTERN.finditer(value)}
    )
    if not kinds:
        return value
    logging.getLogger(__name__).warning(
        "Secret pattern detected at %s: %s", stage, kinds
    )
    if mode == "block":
        code = 502 if stage == "response" else 400
        raise HTTPException(code, "Content contains a credential pattern")
    return scrub(value) if mode == "redact" else value


def install_log_scrubber(exact: tuple[str, ...]) -> None:
    def record_factory(*args, **kwargs):
        record = _base_record_factory(*args, **kwargs)
        try:
            record.msg = scrub(record.getMessage(), exact)
        except (TypeError, ValueError):
            record.msg = "Log message could not be formatted"
        record.args = ()
        # Exception messages and trace locals can contain input and credentials.
        if record.exc_info:
            record.msg += " [exception details omitted]"
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
        return record

    logging.setLogRecordFactory(record_factory)
