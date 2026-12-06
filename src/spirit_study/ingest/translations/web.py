"""Parse the World English Bible USFM into verse rows."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

FOOTNOTE = re.compile(r"\\f\b.*?\\f\*", re.S)
XREF = re.compile(r"\\x\b.*?\\x\*", re.S)
WORD = re.compile(r"\\w\s+([^|\\]+)\|[^\\]*?\\w\*")
MARKER = re.compile(r"\\[a-z0-9]+\*?", re.I)
WHITESPACE = re.compile(r"\s+")

TEXT_MARKERS = {
    "q",
    "q1",
    "q2",
    "q3",
    "q4",
    "li",
    "li1",
    "li2",
    "li3",
    "pi",
    "pi1",
    "pi2",
    "m",
    "mi",
    "nb",
    "cls",
}

INSERT = """
INSERT OR REPLACE INTO verse_text (translation, book, chapter, verse, text)
VALUES (?, ?, ?, ?, ?)
"""

CANONICAL_BOOKS = {
    "Gen", "Exo", "Lev", "Num", "Deu", "Jos", "Jdg", "Rut", "1Sa", "2Sa",
    "1Ki", "2Ki", "1Ch", "2Ch", "Ezr", "Neh", "Est", "Job", "Psa", "Pro",
    "Ecc", "Sng", "Isa", "Jer", "Lam", "Ezk", "Dan", "Hos", "Jol", "Amo",
    "Oba", "Jon", "Mic", "Nam", "Hab", "Zep", "Hag", "Zec", "Mal",
    "Mat", "Mrk", "Luk", "Jhn", "Act", "Rom", "1Co", "2Co", "Gal", "Eph",
    "Php", "Col", "1Th", "2Th", "1Ti", "2Ti", "Tit", "Phm", "Heb", "Jas",
    "1Pe", "2Pe", "1Jn", "2Jn", "3Jn", "Jud", "Rev",
}


def clean_usfm(text: str) -> str:
    """Strip USFM markup while keeping the readable verse text."""
    text = FOOTNOTE.sub(" ", text)
    text = XREF.sub(" ", text)
    text = WORD.sub(r"\1", text)
    text = MARKER.sub(" ", text)
    return WHITESPACE.sub(" ", text).strip()


def parse_usfm(path: Path) -> list[tuple[str, int, int, str]]:
    """Parse one USFM book into ``(book, chapter, verse, text)`` rows."""
    book: str | None = None
    chapter: int | None = None
    verse: int | None = None
    buffer: list[str] = []
    rows: list[tuple[str, int, int, str]] = []

    def flush() -> None:
        nonlocal buffer
        if book is not None and chapter is not None and verse is not None:
            cleaned = clean_usfm(" ".join(buffer))
            if cleaned:
                rows.append((book, chapter, verse, cleaned))
        buffer = []

    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.rstrip()
        if line.startswith("\\id "):
            flush()
            book = line.split()[1].title()
        elif line.startswith("\\c "):
            flush()
            chapter = int(line.split()[1])
            verse = None
        elif line.startswith("\\v "):
            flush()
            number, _, text = line[3:].strip().partition(" ")
            verse = int(re.split(r"[-–,]", number)[0])
            buffer = [text]
        elif line.startswith("\\"):
            marker = line[1:].split(" ", 1)[0].rstrip("*").lower()
            if marker in TEXT_MARKERS and " " in line:
                buffer.append(line.split(" ", 1)[1])
        elif verse is not None:
            buffer.append(line)
    flush()
    return rows


def ingest_web(connection: sqlite3.Connection, usfm_dir: Path) -> dict[str, int]:
    """Ingest every WEB USFM book into ``verse_text``."""
    rows: list[tuple[str, int, int, str]] = []
    files = 0
    for path in sorted(usfm_dir.glob("*.usfm")):
        if "FRT" in path.name or "GLO" in path.name:
            continue
        rows.extend(row for row in parse_usfm(path) if row[0] in CANONICAL_BOOKS)
        files += 1
    connection.execute("DELETE FROM verse_text WHERE translation = 'WEB'")
    connection.executemany(
        INSERT,
        [("WEB", book, chapter, verse, text) for book, chapter, verse, text in rows],
    )
    connection.commit()
    return {"files": files, "verses": len(rows)}
