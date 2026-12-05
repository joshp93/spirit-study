"""Strong's tag parsing."""

from __future__ import annotations

import re

STRONG_TOKEN = re.compile(r"[HG]\d{4}[A-Z]?")
BRACED_ROOT = re.compile(r"\{([HG]\d{4}[A-Z]?)([^}]*)\}")
GRAMMATICAL_MORPHEME = re.compile(r"[HG]9\d{3}[A-Z]?")
LOCAL_PART = re.compile(r"([HG]\d{4})([A-Z]?)")


def split_strong(token: str) -> tuple[str, str | None]:
    """Split a Strong's token into its base number and disambiguation letter."""
    core = token.split("_", 1)[0]
    match = LOCAL_PART.fullmatch(core)
    if match is None:
        return core, None
    return match.group(1), match.group(2) or None


def root_token(tag_field: str) -> str | None:
    """Return the lexical root token from a dStrongs field."""
    braced = BRACED_ROOT.findall(tag_field)
    if braced:
        return braced[0][0]
    for token in STRONG_TOKEN.findall(tag_field):
        if GRAMMATICAL_MORPHEME.fullmatch(token) is None:
            return token
    return None


def tag_segments(tag_field: str) -> list[str]:
    """Split a dStrongs field into its slash-separated elements."""
    return [segment for segment in tag_field.split("/") if segment]


def root_index(segments: list[str], root: str) -> int:
    """Return the position of the lexical root among the tag segments."""
    for index, segment in enumerate(segments):
        if root_token(segment) == root:
            return index
    return 0
