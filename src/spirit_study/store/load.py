"""Bulk loading of parsed records."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from spirit_study.ingest.stepbible.model import VariantReading

if TYPE_CHECKING:
    from spirit_study.ingest.syntax.macula import (
        MaculaClause,
        MaculaSentence,
        MaculaToken,
    )

TOKEN_COLUMNS = (
    "corpus",
    "text_type",
    "book",
    "chapter",
    "verse",
    "word",
    "ref",
    "ref_alt",
    "ref_org",
    "surface",
    "normalized",
    "transliteration",
    "gloss",
    "strong_base",
    "strong_disambig",
    "lemma",
    "morphology",
    "corpus_section",
    "source_file",
    "source_line",
    "occ_key",
)

TOKEN_INSERT = (
    f"INSERT INTO token ({', '.join(TOKEN_COLUMNS)}) "
    f"VALUES ({', '.join('?' for _ in TOKEN_COLUMNS)})"
)

EDITION_STAGE = (
    "CREATE TEMP TABLE IF NOT EXISTS edition_stage "
    "(occ_key TEXT, edition TEXT, displacement TEXT)"
)
EDITION_FLUSH = """
INSERT OR IGNORE INTO edition_membership (token_id, edition, displacement)
SELECT t.id, s.edition, s.displacement
FROM edition_stage s JOIN token t ON t.occ_key = s.occ_key
"""

VARIANT_INSERT = """
INSERT INTO variant_reading
    (corpus, book, chapter, verse, word, strong_base, description, editions)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

MACULA_TOKEN_INSERT = """
INSERT OR IGNORE INTO macula_token
    (xml_id, corpus, book, chapter, verse, word, ref, surface, normalized,
     clause_id, sentence_id)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

MACULA_CLAUSE_INSERT = """
INSERT OR IGNORE INTO macula_clause
    (id, corpus, book, chapter, ordinal, token_count, sentence_id, start_ref, end_ref)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

MACULA_SENTENCE_INSERT = """
INSERT OR IGNORE INTO macula_sentence
    (id, corpus, book, chapter, ordinal, token_count)
VALUES (?, ?, ?, ?, ?, ?)
"""


def insert_tokens(connection: sqlite3.Connection, rows: Sequence[tuple[object, ...]]) -> None:
    """Insert parsed token rows."""
    if rows:
        connection.executemany(TOKEN_INSERT, rows)


def insert_editions(
    connection: sqlite3.Connection,
    rows: Iterable[tuple[str, str | None, str]],
    batch_size: int = 100_000,
) -> None:
    """Insert edition memberships as ``(edition, displacement, occ_key)`` rows."""
    connection.execute(EDITION_STAGE)
    batch: list[tuple[str, str | None, str]] = []
    for name, displacement, occ_key in rows:
        batch.append((occ_key, name, displacement))
        if len(batch) >= batch_size:
            connection.executemany(
                "INSERT INTO edition_stage (occ_key, edition, displacement) VALUES (?, ?, ?)",
                batch,
            )
            connection.execute(EDITION_FLUSH)
            connection.execute("DELETE FROM edition_stage")
            batch.clear()
    if batch:
        connection.executemany(
            "INSERT INTO edition_stage (occ_key, edition, displacement) VALUES (?, ?, ?)",
            batch,
        )
        connection.execute(EDITION_FLUSH)
        connection.execute("DELETE FROM edition_stage")


def insert_variants(connection: sqlite3.Connection, variants: Iterable[VariantReading]) -> None:
    """Insert variant-only readings."""
    connection.executemany(
        VARIANT_INSERT,
        [
            (
                item.corpus,
                item.book,
                item.chapter,
                item.verse,
                item.word,
                item.strong_base,
                item.description,
                item.editions,
            )
            for item in variants
        ],
    )


def insert_macula_tokens(
    connection: sqlite3.Connection,
    tokens: Iterable[MaculaToken],
) -> None:
    """Insert Macula tokens."""
    connection.executemany(
        MACULA_TOKEN_INSERT,
        [
            (
                item.xml_id,
                item.corpus,
                item.book,
                item.chapter,
                item.verse,
                item.word,
                item.ref,
                item.surface,
                item.normalized,
                item.clause_id,
                item.sentence_id,
            )
            for item in tokens
        ],
    )


def insert_macula_clauses(
    connection: sqlite3.Connection,
    clauses: Iterable[MaculaClause],
) -> None:
    """Insert Macula clauses."""
    connection.executemany(
        MACULA_CLAUSE_INSERT,
        [
            (
                item.id,
                item.corpus,
                item.book,
                item.chapter,
                item.ordinal,
                item.token_count,
                item.sentence_id,
                item.start_ref,
                item.end_ref,
            )
            for item in clauses
        ],
    )


def insert_macula_sentences(
    connection: sqlite3.Connection,
    sentences: Iterable[MaculaSentence],
) -> None:
    """Insert Macula sentences."""
    connection.executemany(
        MACULA_SENTENCE_INSERT,
        [
            (
                item.id,
                item.corpus,
                item.book,
                item.chapter,
                item.ordinal,
                item.token_count,
            )
            for item in sentences
        ],
    )
