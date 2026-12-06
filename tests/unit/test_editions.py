from __future__ import annotations

import sqlite3

from spirit_study.ingest.stepbible.editions import (
    build_edition_readings,
    displacement_delta,
    edition_summary,
)

SCHEMA = """
CREATE TABLE token (
    id INTEGER PRIMARY KEY,
    corpus TEXT, text_type TEXT, book TEXT, chapter INTEGER, verse INTEGER,
    word INTEGER, ref TEXT, ref_alt TEXT, surface TEXT, normalized TEXT,
    transliteration TEXT, gloss TEXT, strong_base TEXT, strong_disambig TEXT,
    lemma TEXT, morphology TEXT, corpus_section TEXT, source_file TEXT,
    source_line INTEGER, occ_key TEXT UNIQUE
);
CREATE TABLE edition_membership (
    token_id INTEGER, edition TEXT, displacement TEXT,
    PRIMARY KEY (token_id, edition)
);
CREATE TABLE variant_reading (
    id INTEGER PRIMARY KEY, corpus TEXT, book TEXT, chapter INTEGER, verse INTEGER,
    word INTEGER, strong_base TEXT, description TEXT, editions TEXT
);
CREATE TABLE edition_reading (
    id INTEGER PRIMARY KEY, edition TEXT NOT NULL, reading_key TEXT NOT NULL,
    occ_key TEXT, source TEXT NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL, word INTEGER NOT NULL, strong_base TEXT NOT NULL,
    present INTEGER NOT NULL, position INTEGER, displacement TEXT,
    UNIQUE (edition, reading_key)
);
"""


def make_connection() -> sqlite3.Connection:
    """Create a small Greek verse with edition memberships."""
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    tokens = [
        (1, 1, "G2316", "greek_nt:Mat.1.1#01:NKO"),
        (2, 2, "G4151", "greek_nt:Mat.1.1#02:NKO"),
        (3, 3, "G2316", "greek_nt:Mat.1.1#03:NKO"),
    ]
    for token_id, word, base, key in tokens:
        connection.execute(
            """
            INSERT INTO token
                (id, corpus, text_type, book, chapter, verse, word, ref, ref_alt,
                 surface, normalized, transliteration, gloss, strong_base,
                 strong_disambig, lemma, morphology, corpus_section, source_file,
                 source_line, occ_key)
            VALUES (?, 'greek_nt', 'NKO', 'Mat', 1, 1, ?, 'Mat.1.1', NULL,
                    '', '', NULL, '', ?, NULL, NULL, NULL, 'Gospels', 'x', 1, ?)
            """,
            (token_id, word, base, key),
        )
    connection.executemany(
        "INSERT INTO edition_membership (token_id, edition, displacement) VALUES (?, ?, ?)",
        [
            (1, "NA28", None),
            (1, "SBL", None),
            (1, "TR", None),
            (2, "NA28", "»2"),
            (2, "SBL", "»2"),
            (3, "NA28", None),
            (3, "SBL", None),
            (3, "TR", None),
        ],
    )
    return connection


def test_displacement_delta() -> None:
    assert displacement_delta("»2") == 2
    assert displacement_delta("«6") == -6
    assert displacement_delta(None) == 0
    assert displacement_delta("bad") == 0


def test_reconstruction_respects_membership_and_displacement() -> None:
    connection = make_connection()
    stats = build_edition_readings(connection)
    assert stats["verses"] == 1

    rows = {
        (row["edition"], row["reading_key"]): row
        for row in connection.execute("SELECT * FROM edition_reading")
    }
    na28 = rows[("NA28", "base:greek_nt:Mat.1.1#02:NKO")]
    assert na28["present"] == 1
    assert na28["position"] == 3
    assert na28["displacement"] == "»2"

    tr = rows[("TR", "base:greek_nt:Mat.1.1#02:NKO")]
    assert tr["present"] == 0
    assert tr["position"] is None


def test_summary_counts_present_rows() -> None:
    connection = make_connection()
    build_edition_readings(connection)
    summary = {row["edition"]: row for row in edition_summary(connection)}
    assert summary["NA28"]["present"] == 1
    assert summary["TR"]["present"] == 0
