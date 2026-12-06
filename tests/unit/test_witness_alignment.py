from __future__ import annotations

from spirit_study.context.witnesses import _focus_match, is_focus_reading
from spirit_study.text.alignment import align_tokens, similarity


def test_exact_alignment_is_confident() -> None:
    alignment = align_tokens(["α", "β", "γ"], ["α", "β", "γ"])
    assert alignment.mapping == {0: (0,), 1: (1,), 2: (2,)}
    assert alignment.confidence == 1.0


def test_prefix_split_is_matched_by_concatenation() -> None:
    alignment = align_tokens(["ורוח"], ["ו", "רוח"])
    assert alignment.mapping[0] == (0, 1)
    assert alignment.confidence == 1.0


def test_spelling_variant_still_aligns() -> None:
    alignment = align_tokens(["πνευμα"], ["πνα"], min_similarity=0.5)
    assert alignment.mapping[0] == (0,)


def test_gap_is_reported() -> None:
    alignment = align_tokens(["α", "β", "γ"], ["α", "γ"])
    assert 1 not in alignment.mapping
    assert alignment.confidence < 1.0


def test_unrelated_tokens_are_not_matched() -> None:
    alignment = align_tokens(["α", "β"], ["ξ", "ψ"], min_similarity=0.8)
    assert alignment.mapping == {}


def test_similarity_bounds() -> None:
    assert similarity("abc", "abc") == 1.0
    assert similarity("abc", "abd") < 1.0
    assert similarity("", "abc") == 0.0


def test_focus_match_corrects_a_drifted_mapping() -> None:
    witness = [
        {"normalized": "τω"},
        {"normalized": "πνευμα"},
        {"normalized": "αγιω"},
    ]
    positions, score = _focus_match("greek_nt", "πνευματι", witness, (0, 1), 1, 3, 3)
    assert positions == (1,)
    assert score >= 0.7


def test_focus_match_accepts_inflected_forms_of_the_lexeme() -> None:
    witness = [{"normalized": "πνευμα"}]
    positions, score = _focus_match("greek_nt", "πνευματοσ", witness, None, 0, 1, 1)
    assert positions == (0,)
    assert score == 1.0


def test_focus_match_reports_no_match_for_unrelated_tokens() -> None:
    witness = [{"normalized": "και"}, {"normalized": "λογον"}]
    positions, _score = _focus_match("greek_nt", "πνευμα", witness, None, 0, 1, 2)
    assert positions is None


def test_focus_reading_detection() -> None:
    assert is_focus_reading("greek_nt", "πνευμα")
    assert is_focus_reading("greek_nt", "πν")
    assert not is_focus_reading("greek_nt", "καρδια")
    assert is_focus_reading("hebrew_ot", "ורוח")
    assert not is_focus_reading("hebrew_ot", "ורק")
