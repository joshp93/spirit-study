from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from spirit_study.ingest.versification import (
    ingest_versification,
    mapping_rows,
    parse_reference,
    to_english,
    to_org,
)

SCHEMA = """
CREATE TABLE versification (
    scheme TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    org_book TEXT NOT NULL,
    org_chapter INTEGER NOT NULL,
    org_verse INTEGER NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (scheme, book, chapter, verse)
);
CREATE INDEX idx_versification_org
    ON versification (scheme, org_book, org_chapter, org_verse);
"""


def make_connection(directory: Path) -> sqlite3.Connection:
    """Create an in-memory database and load a small mapping."""
    (directory / "eng.json").write_text(
        json.dumps(
            {
                "mappedVerses": {
                    "PSA 3:0-8": "PSA 3:1-9",
                    "JOL 2:28-32": "JOL 3:1-5",
                }
            }
        ),
        encoding="utf-8",
    )
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    ingest_versification(connection, directory)
    return connection


def test_parse_reference_range() -> None:
    assert parse_reference("PSA 3:0-8") == ("Psa", 3, 0, 8)
    assert parse_reference("JOL 3:1") == ("Jol", 3, 1, 1)
    assert parse_reference("TOB 1:1") is None


def test_mapping_rows_expands_ranges() -> None:
    rows = mapping_rows({"mappedVerses": {"PSA 3:0-8": "PSA 3:1-9"}})
    assert len(rows) == 9
    assert rows[0] == ("Psa", 3, 0, "Psa", 3, 1, "range")
    assert rows[-1] == ("Psa", 3, 8, "Psa", 3, 9, "range")


def test_to_english_and_back(tmp_path: Path) -> None:
    connection = make_connection(tmp_path)
    assert to_english(connection, "Psa", 3, 2) == ("Psa", 3, 1)
    assert to_org(connection, "Psa", 3, 1) == ("Psa", 3, 2)
    assert to_english(connection, "Psa", 4, 1) == ("Psa", 4, 1)
