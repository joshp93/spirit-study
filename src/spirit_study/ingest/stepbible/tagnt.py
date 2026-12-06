"""TAGNT row and variant parsing."""

from __future__ import annotations

import re

from spirit_study.ingest.stepbible.dstrong import STRONG_TOKEN, split_strong
from spirit_study.ingest.stepbible.model import ParsedToken, VariantReading
from spirit_study.text.greek import normalized_greek
from spirit_study.text.refs import RecordId, corpus_section

SURFACE_AND_TRANSLITERATION = re.compile(r"^(?P<surface>.+?)\s*\((?P<translit>[^)]*)\)$")
EDITION_ITEM = re.compile(r"(?P<name>[A-Za-z0-9]+)(?P<displacement>[»«]\d+)?")
EDITION_LIST = re.compile(r"in:\s*([A-Za-z0-9+»« ]+)")
KNOWN_EDITIONS = frozenset({"NA27", "NA28", "TR", "Tyn", "Treg", "SBL", "Byz", "WH"})


def split_surface(text: str) -> tuple[str, str | None]:
    """Split TAGNT's ``surface (transliteration)`` field."""
    match = SURFACE_AND_TRANSLITERATION.match(text)
    if match is None:
        return text.strip(), None
    return match.group("surface").strip(), match.group("translit").strip() or None


def parse_editions(field: str) -> list[tuple[str, str | None]]:
    """Parse an edition membership field into name and displacement pairs."""
    editions: list[tuple[str, str | None]] = []
    for item in field.split("+"):
        match = EDITION_ITEM.fullmatch(item.strip())
        if match is not None and match.group("name") in KNOWN_EDITIONS:
            editions.append((match.group("name"), match.group("displacement")))
    return editions


def parse_tagnt(
    line: str,
    record: RecordId,
    source_file: str,
    source_line: int,
) -> ParsedToken | None:
    """Parse one TAGNT word record."""
    fields = line.split("\t")
    if len(fields) < 6:
        return None
    tag = fields[3]
    match = STRONG_TOKEN.search(tag)
    if match is None:
        return None
    base, disambiguation = split_strong(match.group(0))
    surface, transliteration = split_surface(fields[1])
    lemma = fields[4].split("=", 1)[0].strip() if len(fields) > 4 and fields[4] else None
    morphology = tag.split("=", 1)[1].strip() if "=" in tag else None
    return ParsedToken(
        corpus="greek_nt",
        text_type=record.text_type,
        book=record.book,
        chapter=record.chapter,
        verse=record.verse,
        word=record.word,
        ref=record.ref,
        ref_alt=record.alt_verse,
        surface=surface,
        normalized=normalized_greek(surface),
        transliteration=transliteration,
        gloss=fields[2],
        strong_base=base,
        strong_disambig=disambiguation,
        lemma=lemma,
        morphology=morphology,
        corpus_section=corpus_section(record.book, "greek_nt"),
        source_file=source_file,
        source_line=source_line,
    )


def parse_variant(record: RecordId, line: str) -> VariantReading | None:
    """Parse a G4151 reading recorded only in TAGNT's meaning-variants column."""
    fields = line.split("\t")
    if len(fields) < 7 or not fields[6]:
        return None
    match = STRONG_TOKEN.search(fields[6])
    if match is None:
        return None
    base, _ = split_strong(match.group(0))
    editions_match = EDITION_LIST.search(fields[6])
    return VariantReading(
        corpus="greek_nt",
        book=record.book,
        chapter=record.chapter,
        verse=record.verse,
        word=record.word,
        strong_base=base,
        description=fields[6],
        editions=editions_match.group(1).strip() if editions_match else None,
    )
