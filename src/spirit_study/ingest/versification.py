"""Load the Copenhagen Alliance English-to-Hebrew versification mapping."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

REFERENCE = re.compile(
    r"^(?P<book>[1-3]?[A-Z]+)\s+(?P<chapter>\d+):(?P<start>\d+)(?:-(?P<end>\d+))?$"
)
CANONICAL = {
    "Gen", "Exo", "Lev", "Num", "Deu", "Jos", "Jdg", "Rut", "1Sa", "2Sa",
    "1Ki", "2Ki", "1Ch", "2Ch", "Ezr", "Neh", "Est", "Job", "Psa", "Pro",
    "Ecc", "Sng", "Isa", "Jer", "Lam", "Ezk", "Dan", "Hos", "Jol", "Amo",
    "Oba", "Jon", "Mic", "Nam", "Hab", "Zep", "Hag", "Zec", "Mal",
}
INSERT = """
INSERT OR REPLACE INTO versification
    (scheme, book, chapter, verse, org_book, org_chapter, org_verse, kind)
VALUES ('eng', ?, ?, ?, ?, ?, ?, ?)
"""


def book_code(value: str) -> str:
    """Normalise an uppercase scheme book code to the corpus spelling."""
    return value.title()


def parse_reference(value: str) -> tuple[str, int, int, int] | None:
    """Parse ``BOOK C:V`` or ``BOOK C:V-V`` into a book, chapter and verse range."""
    match = REFERENCE.match(value.strip())
    if match is None:
        return None
    book = book_code(match.group("book"))
    if book not in CANONICAL:
        return None
    start = int(match.group("start"))
    end = int(match.group("end") or start)
    return book, int(match.group("chapter")), start, end


def mapping_rows(payload: dict[str, object]) -> list[tuple[object, ...]]:
    """Expand an ``eng.json`` payload into English-to-Hebrew verse rows."""
    rows: list[tuple[object, ...]] = []
    mapped = payload.get("mappedVerses", {})
    if not isinstance(mapped, dict):
        return rows
    for english, hebrew in mapped.items():
        source = parse_reference(str(english))
        target = parse_reference(str(hebrew))
        if source is None or target is None:
            continue
        book, chapter, start, end = source
        org_book, org_chapter, org_start, org_end = target
        kind = "verse" if start == end and org_start == org_end else "range"
        for offset, verse in enumerate(range(start, end + 1)):
            span = org_end - org_start
            org_verse = org_start + offset if span == end - start else org_start
            rows.append(
                (book, chapter, verse, org_book, org_chapter, org_verse, kind)
            )
    return rows


def ingest_versification(connection: sqlite3.Connection, directory: Path) -> dict[str, int]:
    """Load the English mapping into the ``versification`` table."""
    payload = json.loads((directory / "eng.json").read_text(encoding="utf-8"))
    rows = mapping_rows(payload)
    connection.execute("DELETE FROM versification WHERE scheme = 'eng'")
    connection.executemany(INSERT, rows)
    connection.commit()
    return {"mappings": len(rows)}


def to_english(
    connection: sqlite3.Connection,
    book: str,
    chapter: int,
    verse: int,
) -> tuple[str, int, int]:
    """Return the English versification reference for a Hebrew-numbered verse."""
    row = connection.execute(
        """
        SELECT book, chapter, verse FROM versification
        WHERE scheme = 'eng'
          AND org_book = ? AND org_chapter = ? AND org_verse = ?
        ORDER BY book, chapter, verse
        LIMIT 1
        """,
        (book, chapter, verse),
    ).fetchone()
    if row is None:
        return book, chapter, verse
    return str(row["book"]), int(row["chapter"]), int(row["verse"])


def to_org(
    connection: sqlite3.Connection,
    book: str,
    chapter: int,
    verse: int,
) -> tuple[str, int, int]:
    """Return the Hebrew versification reference for an English-numbered verse."""
    row = connection.execute(
        """
        SELECT org_book, org_chapter, org_verse FROM versification
        WHERE scheme = 'eng' AND book = ? AND chapter = ? AND verse = ?
        LIMIT 1
        """,
        (book, chapter, verse),
    ).fetchone()
    if row is None:
        return book, chapter, verse
    return str(row["org_book"]), int(row["org_chapter"]), int(row["org_verse"])
