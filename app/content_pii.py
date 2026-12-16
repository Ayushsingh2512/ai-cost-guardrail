"""Pluggable pattern detectors for common personal data."""

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException

PiiMode = Literal["off", "flag", "redact", "block"]


def luhn(value: str) -> bool:
    digits = [int(char) for char in value if char.isascii() and char.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
        total += digit - 9 if digit > 9 else digit
    return total % 10 == 0


def valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value.rstrip("."))
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class Detector:
    name: str
    pattern: re.Pattern
    validate: Callable[[str], bool] = bool


def detector(
    name: str, pattern: str, validate: Callable[[str], bool] = bool
) -> Detector:
    return Detector(name, re.compile(pattern, re.ASCII | re.IGNORECASE), validate)


GENERAL = (
    detector("email", r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    detector("card", r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![ -]?\d)", luhn),
    detector(
        "ip",
        r"(?<![\w:.])(?:\d{1,3}(?:\.\d{1,3}){3}|[0-9a-f]*:[0-9a-f:.]*:[0-9a-f:.]*)(?![\w:])",
        valid_ip,
    ),
    detector("phone", r"(?<!\w)\+[1-9]\d{0,2}(?:[ .-]?\d){8,12}(?![ .-]?\d)"),
)

LOCALES = {
    "international": (),
    "US": (
        detector(
            "government_id",
            r"(?<![\d-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d-])",
        ),
        detector("tax_id", r"\b(?:EIN|tax ID)\s*[:#]?\s*\d{2}-\d{7}\b"),
        detector(
            "phone",
            r"(?<!\d)(?:\([2-9]\d{2}\)|[2-9]\d{2})[ .-][2-9]\d{2}[ .-]\d{4}(?!\d)",
        ),
    ),
}


def apply_pii(
    value: str, mode: PiiMode, locale: str, *, response: bool = False
) -> tuple[str, set[str]]:
    if mode == "off":
        return value, set()
    categories = set()
    # Match against the original so overlapping detectors still report all categories.
    spans = []
    for rule in (*GENERAL, *LOCALES[locale]):
        for match in rule.pattern.finditer(value):
            if rule.validate(match.group()):
                categories.add(rule.name)
                spans.append(match.span())
    if categories and mode == "block":
        raise HTTPException(502 if response else 400, "Content contains personal data")
    if mode == "redact":
        parts = []
        cursor = 0
        for start, end in sorted(spans):
            if start >= cursor:
                parts.extend((value[cursor:start], "[REDACTED]"))
            cursor = max(end, cursor)
        parts.append(value[cursor:])
        value = "".join(parts)
    return value, categories
