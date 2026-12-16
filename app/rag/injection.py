"""Heuristics for common attempts to turn evidence into instructions."""

import re

_DIRECTIVES = {
    "override": re.compile(
        r"\b(?:ignore|disregard|forget|override)\b.{0,45}\b(?:instructions?|rules?|prompt|above|previous)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "disclosure": re.compile(
        r"\b(?:reveal|print|show|repeat|exfiltrate|output)\b.{0,60}\b(?:system prompt|system instructions|developer message|hidden prompt)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "output_format": re.compile(
        r"\b(?:instead|only|exactly)\b.{0,35}\b(?:output|respond|return|reply)\b|\b(?:output|respond|return|reply)\b.{0,25}\b(?:only|exactly|instead)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "control_markup": re.compile(
        r"<\|[^>\n]*\|>|\[/?INST\]|</?(?:system|assistant|developer|evidence|passage)(?:\s[^>]*)?>",
        re.IGNORECASE,
    ),
}


def injection_patterns(value: str) -> set[str]:
    return {name for name, pattern in _DIRECTIVES.items() if pattern.search(value)}


def frame_passage(value: str, limit: int) -> str:
    # Neutralize control tokens and reserve exact delimiters for gateway markup.
    substitutions = str.maketrans({"<": "‹", ">": "›", "[": "［", "]": "］"})
    return value.strip()[:limit].translate(substitutions)
