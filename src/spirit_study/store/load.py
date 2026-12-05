"""Bulk loading of parsed records."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence

from spirit_study.ingest.stepbible.model import VariantReading

TOKEN_COLUMNS = (
    "corpus",
    "text_type",
    "book",
    "chapter",
    "verse",
    "word",
    "ref",
    "ref_alt",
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

EDITION_INSERT = """
INSERT OR IGNORE INTO edition_membership (token_id, edition, displacement)
SELECT id, ?, ? FROM token WHERE occ_key = ?
"""

VARIANT_INSERT = """
INSERT INTO variant_reading
    (corpus, book, chapter, verse, word, strong_base, description, editions)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""


def insert_tokens(connection: sqlite3.Connection, rows: Sequence[tuple[object, ...]]) -> None:
    """Insert parsed token rows."""
    if rows:
        connection.executemany(TOKEN_INSERT, rows)


def insert_editions(
    connection: sqlite3.Connection,
    rows: Iterable[tuple[str, str | None, str]],
) -> None:
    """Insert edition memberships as ``(edition, displacement, occ_key)`` rows."""
    connection.executemany(EDITION_INSERT, rows)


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
