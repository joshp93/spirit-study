from __future__ import annotations

from spirit_study.context.align import align_verse


def test_exact_alignment() -> None:
    alignment = align_verse(["a", "b", "c"], ["a", "b", "c"])
    assert alignment.mapping == {0: 0, 1: 1, 2: 2}
    assert alignment.confidence == 1.0


def test_concat_alignment_covers_prefix() -> None:
    alignment = align_verse(["ab", "c"], ["a", "b", "c"])
    assert alignment.mapping == {0: 0, 1: 2}
    assert alignment.confidence == 1.0


def test_insertion_in_step_is_unmapped() -> None:
    alignment = align_verse(["a", "x", "b"], ["a", "b"])
    assert alignment.mapping[0] == 0
    assert alignment.mapping[2] == 1
    assert 1 not in alignment.mapping
    assert alignment.confidence == 2 / 3


def test_insertion_in_macula_is_skipped() -> None:
    alignment = align_verse(["a", "b"], ["a", "x", "b"])
    assert alignment.mapping[0] == 0
    assert alignment.mapping[1] == 2
    assert alignment.confidence == 1.0


def test_empty_inputs() -> None:
    assert align_verse([], ["a"]).confidence == 0.0
    assert align_verse(["a"], []).confidence == 0.0
