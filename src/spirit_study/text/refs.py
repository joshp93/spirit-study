"""Reference parsing and corpus sections."""

from __future__ import annotations

import re
from dataclasses import dataclass

RECORD_RE = re.compile(
    r"^(?P<book>[1-3]?[A-Za-z]+)\.(?P<chapter>\d+)\.(?P<verse>\d+)"
    r"(?:\((?P<alt>[^)]*)\))?#(?P<word>\d+)=(?P<type>[^\t]+)$"
)

HEBREW_SECTIONS = {
    "Gen": "Torah",
    "Exo": "Torah",
    "Lev": "Torah",
    "Num": "Torah",
    "Deu": "Torah",
    "Jos": "Former Prophets",
    "Jdg": "Former Prophets",
    "1Sa": "Former Prophets",
    "2Sa": "Former Prophets",
    "1Ki": "Former Prophets",
    "2Ki": "Former Prophets",
    "Isa": "Latter Prophets",
    "Jer": "Latter Prophets",
    "Ezk": "Latter Prophets",
    "Hos": "Latter Prophets",
    "Jol": "Latter Prophets",
    "Amo": "Latter Prophets",
    "Oba": "Latter Prophets",
    "Jon": "Latter Prophets",
    "Mic": "Latter Prophets",
    "Nam": "Latter Prophets",
    "Nah": "Latter Prophets",
    "Hab": "Latter Prophets",
    "Zep": "Latter Prophets",
    "Hag": "Latter Prophets",
    "Zec": "Latter Prophets",
    "Mal": "Latter Prophets",
    "Psa": "Writings",
    "Pro": "Writings",
    "Job": "Writings",
    "Sng": "Writings",
    "Rut": "Writings",
    "Lam": "Writings",
    "Ecc": "Writings",
    "Est": "Writings",
    "Dan": "Writings",
    "Ezr": "Writings",
    "Neh": "Writings",
    "1Ch": "Writings",
    "2Ch": "Writings",
}

GREEK_SECTIONS = {
    "Mat": "Gospels",
    "Mrk": "Gospels",
    "Luk": "Gospels",
    "Jhn": "Gospels",
    "Act": "Acts",
    "Rom": "Pauline",
    "1Co": "Pauline",
    "2Co": "Pauline",
    "Gal": "Pauline",
    "Eph": "Pauline",
    "Php": "Pauline",
    "Col": "Pauline",
    "1Th": "Pauline",
    "2Th": "Pauline",
    "1Ti": "Pauline",
    "2Ti": "Pauline",
    "Tit": "Pauline",
    "Phm": "Pauline",
    "Heb": "Pauline",
    "Jas": "General",
    "1Pe": "General",
    "2Pe": "General",
    "1Jn": "General",
    "2Jn": "General",
    "3Jn": "General",
    "Jud": "General",
    "Rev": "Apocalypse",
}


@dataclass(frozen=True)
class RecordId:
    """A parsed STEPBible record identifier."""

    book: str
    chapter: int
    verse: int
    alt_verse: str | None
    word: int
    text_type: str

    @property
    def ref(self) -> str:
        """Return the canonical English-style reference."""
        return f"{self.book}.{self.chapter}.{self.verse}"

    @property
    def key(self) -> str:
        """Return a stable key for the word slot."""
        return f"{self.book}.{self.chapter}.{self.verse}#{self.word:02d}"


def parse_record_id(head: str) -> RecordId | None:
    """Parse the first tab-separated field into a record identifier."""
    match = RECORD_RE.match(head)
    if match is None:
        return None
    return RecordId(
        book=match.group("book"),
        chapter=int(match.group("chapter")),
        verse=int(match.group("verse")),
        alt_verse=match.group("alt"),
        word=int(match.group("word")),
        text_type=match.group("type"),
    )


def corpus_section(book: str, corpus: str) -> str:
    """Return the section a book belongs to within its corpus."""
    table = GREEK_SECTIONS if corpus == "greek_nt" else HEBREW_SECTIONS
    return table.get(book, "Unknown")
