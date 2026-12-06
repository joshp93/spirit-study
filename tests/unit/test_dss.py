from __future__ import annotations

from pathlib import Path

from spirit_study.ingest.witnesses.dss import (
    is_focus_lexeme,
    load_dss,
    map_word_scrolls,
    parse_otype,
    read_tf_edges,
    read_tf_values,
)

HEADER = "@node\n@description=test\n\n"
EDGE_HEADER = "@edge\n@description=test\n\n"


def write_feature(directory: Path, name: str, values: list[str], start: int = 100) -> None:
    """Write a minimal Text-Fabric node feature."""
    lines = [HEADER.rstrip("\n"), f"{start}\t{values[0]}"]
    lines.extend(values[1:])
    (directory / f"{name}.tf").write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_dss(tmp_path: Path) -> Path:
    """Create a minimal DSS feature set with line and word containment."""
    (tmp_path / "otype.tf").write_text(
        "@node\n\n1-50\tsign\n51-60\tline\n100-110\tword\n111-120\tlex\n",
        encoding="utf-8",
    )
    (tmp_path / "scroll.tf").write_text(
        HEADER + "51\t1QTest\n" + "\n".join(["1QTest"] * 9) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "oslots.tf").write_text(
        EDGE_HEADER
        + "51\t1-6\n"
        + "100\t1\n101\t2\n102\t3\n103\t4\n104\t5\n105\t6\n",
        encoding="utf-8",
    )
    write_feature(tmp_path, "book", ["Gen"] * 6)
    write_feature(tmp_path, "chapter", ["1"] * 6)
    write_feature(tmp_path, "verse", ["1"] * 6)
    write_feature(tmp_path, "biblical", ["1"] * 6)
    write_feature(tmp_path, "full", ["ורוח", "על", "פני", "המים", "ויאמר", "אלהים"])
    write_feature(tmp_path, "lex", ["רוח", "על", "פנה", "מים", "אמר", "אלהים"])
    return tmp_path


def test_read_tf_values_increments_nodes(tmp_path: Path) -> None:
    path = tmp_path / "feature.tf"
    path.write_text(HEADER + "5\ta\nb\nc\n", encoding="utf-8")
    assert list(read_tf_values(path)) == [(5, "a"), (6, "b"), (7, "c")]


def test_read_tf_edges_increments_implicit_node(tmp_path: Path) -> None:
    path = tmp_path / "oslots.tf"
    path.write_text(EDGE_HEADER + "51\t1-6\n2\n52\t3\n", encoding="utf-8")
    assert list(read_tf_edges(path)) == [(51, "1-6"), (52, "2"), (52, "3")]


def test_parse_otype_ranges(tmp_path: Path) -> None:
    path = tmp_path / "otype.tf"
    path.write_text("@node\n\n100-110\tword\n111-120\tlex\n", encoding="utf-8")
    assert parse_otype(path) == {"word": (100, 110), "lex": (111, 120)}


def test_map_word_scrolls_uses_line_containment(tmp_path: Path) -> None:
    make_dss(tmp_path)
    scrolls = map_word_scrolls(
        tmp_path / "oslots.tf",
        (1, 50),
        (51, 60),
        (100, 110),
        {51: "1QTest"},
    )
    assert scrolls[100] == "1QTest"
    assert scrolls[105] == "1QTest"


def test_focus_lexeme_matches_homonym_suffix() -> None:
    assert is_focus_lexeme("רוּחַ")
    assert is_focus_lexeme("רוח_5")
    assert not is_focus_lexeme("רֵיחַ")


def test_load_dss_extracts_reading_and_verse(tmp_path: Path) -> None:
    scrolls = load_dss(make_dss(tmp_path))
    assert len(scrolls) == 1
    scroll = scrolls[0]
    assert scroll.scroll == "1QTest"
    assert scroll.readings[0].node == 100
    words = scroll.verses[("Gen", 1, 1)]
    assert [word.surface for word in words] == [
        "ורוח",
        "על",
        "פני",
        "המים",
        "ויאמר",
        "אלהים",
    ]
