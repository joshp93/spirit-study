from __future__ import annotations

from spirit_study.ingest.witnesses.cntr import (
    expand_nomina_sacra,
    parse_verse_line,
    parse_word,
    split_segments,
)


def test_parse_normal_verse() -> None:
    verse = parse_verse_line(
        "40001018 /του δε =ιυ =χυ η γενε/σισ ουτωσ ην εκ =πνσ α/γιου"
    )
    assert verse is not None
    assert (verse.book, verse.chapter, verse.verse) == ("Mat", 1, 18)
    assert verse.status == "present"
    assert any(token.normalized == "πνευμα" for token in verse.tokens)


def test_corrections_keep_only_the_final_edit() -> None:
    verse = parse_verse_line("40001002 αβρααμ x{ι/σακ ισακ} {ι/σαακ ισαακ δε}")
    assert verse is not None
    words = [token.normalized for token in verse.tokens]
    assert "ισακ" not in words
    assert words.count("ισαακ") == 2
    assert words[-1] == "δε"


def test_absent_verse() -> None:
    verse = parse_verse_line("40001001 -")
    assert verse is not None
    assert verse.status == "absent"
    assert verse.token_count == 0


def test_lacuna_markers_mark_status() -> None:
    verse = parse_verse_line("40001001 &και *εγενετο")
    assert verse is not None
    assert verse.status == "lacunose"


def test_nomina_sacra_expansion() -> None:
    assert expand_nomina_sacra("=πνσ") == "πνευμα"
    assert expand_nomina_sacra("=θσ") == "θεοσ"
    assert expand_nomina_sacra("πνευμα") == "πνευμα"


def test_parse_word_strips_breaks_and_marks_damage() -> None:
    token = parse_word("ε/%γεννησεν")
    assert token is not None
    assert token.surface == "εγεννησεν"
    assert token.damaged


def test_split_segments_keeps_braces_together() -> None:
    assert split_segments("a x{b c} d") == ["a", "x{b c}", "d"]
