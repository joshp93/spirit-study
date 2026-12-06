"""Greek text normalisation."""

from __future__ import annotations

import unicodedata

PUNCTUATION = frozenset(".,;:·!?()[]{}<>\"'—–-")


def normalized_greek(text: str) -> str:
    """Return lowercase, accent-free, punctuation-free Greek with final sigma folded."""
    decomposed = unicodedata.normalize("NFD", text).lower()
    stripped = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    return "".join(
        char for char in stripped if char not in PUNCTUATION and not char.isspace()
    ).replace("ς", "σ")
