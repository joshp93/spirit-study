from __future__ import annotations

from spirit_study.text.greek import normalized_greek
from spirit_study.text.hebrew import normalized_consonants, strip_points


def test_hebrew_strips_niqqud_and_cantillation() -> None:
    assert normalized_consonants("רוּחַ") == "רוח"
    assert normalized_consonants("ר֣וּחַ") == "רוח"


def test_hebrew_folds_final_forms() -> None:
    assert normalized_consonants("ך") == "כ"
    assert normalized_consonants("ם") == "מ"


def test_hebrew_removes_maqqef_and_separators() -> None:
    assert normalized_consonants("אֶל\\־") == "אל"
    assert normalized_consonants("לְ/ר֣וּחַ") == "לרוח"


def test_strip_points_keeps_consonants() -> None:
    assert strip_points("בְּרֵאשִׁית") == "בראשית"


def test_greek_folds_accents_and_final_sigma() -> None:
    assert normalized_greek("πνεύματος") == "πνευματοσ"
    assert normalized_greek("πνεῦμα") == "πνευμα"
    assert normalized_greek("ΠΝΕΥΜΑ") == "πνευμα"
