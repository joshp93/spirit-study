"""Hebrew text normalisation."""

from __future__ import annotations

import unicodedata

SEPARATORS = frozenset({0x002F, 0x005C, 0x05BE, 0x05C0, 0x05C3, 0x05C6, 0x002D})

FINAL_FORMS = str.maketrans(
    {
        "ך": "כ",
        "ם": "מ",
        "ן": "נ",
        "ף": "פ",
        "ץ": "צ",
    }
)


def strip_points(text: str) -> str:
    """Remove niqqud and cantillation marks."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def normalized_consonants(text: str) -> str:
    """Return a consonantal skeleton for consistency checks."""
    stripped = "".join(char for char in strip_points(text) if ord(char) not in SEPARATORS)
    return stripped.translate(FINAL_FORMS)
