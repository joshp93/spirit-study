"""Greek text normalisation."""

from __future__ import annotations

import unicodedata


def normalized_greek(text: str) -> str:
    """Return lowercase, accent-free Greek with final sigma folded."""
    decomposed = unicodedata.normalize("NFD", text).lower()
    stripped = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    return stripped.replace("ς", "σ")
