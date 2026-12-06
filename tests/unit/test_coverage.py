from __future__ import annotations

import sqlite3

from spirit_study.context.witnesses import _coverage_state, build_coverage

SCHEMA = """
CREATE TABLE witness_verse (
    witness_id TEXT, book TEXT, chapter INTEGER, verse INTEGER,
    status TEXT, token_count INTEGER, text TEXT,
    PRIMARY KEY (witness_id, book, chapter, verse)
);
CREATE TABLE witness_coverage (
    witness_id TEXT, book TEXT, chapter INTEGER,
    verses_present INTEGER, verses_lacunose INTEGER, verses_absent INTEGER,
    verses_total INTEGER,
    PRIMARY KEY (witness_id, book, chapter)
);
"""


def test_coverage_distinguishes_lacuna_from_absence() -> None:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    connection.executemany(
        """
        INSERT INTO witness_verse
            (witness_id, book, chapter, verse, status, token_count, text)
        VALUES (?, ?, ?, ?, ?, ?, NULL)
        """,
        [
            ("w1", "Gen", 1, 1, "present", 10),
            ("w1", "Gen", 1, 2, "lacunose", 3),
            ("w1", "Gen", 1, 3, "absent", 0),
            ("w2", "Exo", 1, 1, "present", 8),
        ],
    )
    build_coverage(connection)
    rows = {
        (row["witness_id"], row["book"], row["chapter"]): row
        for row in connection.execute("SELECT * FROM witness_coverage")
    }
    gen = rows[("w1", "Gen", 1)]
    assert gen["verses_present"] == 1
    assert gen["verses_lacunose"] == 1
    assert gen["verses_absent"] == 1
    assert gen["verses_total"] == 3

    chapters = {("w1", "Gen", 1)}
    books = {("w1", "Gen")}
    assert _coverage_state("w1", "Gen", 1, chapters, books) == "lacuna"
    assert _coverage_state("w1", "Gen", 2, chapters, books) == "lacuna"
    assert _coverage_state("w1", "Exo", 1, chapters, books) == "not_covered"
    assert _coverage_state("w2", "Gen", 1, chapters, books) == "not_covered"
