"""TAHOT row parsing."""

from __future__ import annotations

import re

from spirit_study.ingest.stepbible.dstrong import (
    root_index,
    root_token,
    split_strong,
    tag_segments,
)
from spirit_study.ingest.stepbible.model import ParsedToken
from spirit_study.text.hebrew import normalized_consonants
from spirit_study.text.refs import RecordId, corpus_section

EXPANDED_LEMMA = re.compile(r"\{[HG]\d{4}[A-Z]?=([^=}]+)=")


def _pick(parts: list[str], index: int, expected: int, fallback: str) -> str:
    """Return the part aligned with the root, or the whole field when alignment is unsafe."""
    if len(parts) == expected and index < len(parts):
        return parts[index]
    return fallback


def parse_tahot(
    line: str,
    record: RecordId,
    source_file: str,
    source_line: int,
) -> ParsedToken | None:
    """Parse one TAHOT word record."""
    fields = line.split("\t")
    if len(fields) < 6:
        return None
    tag = fields[4]
    root = root_token(tag)
    if root is None:
        return None
    base, disambiguation = split_strong(root)
    segments = tag_segments(tag)
    index = root_index(segments, root)
    expected = len(segments)
    surface = _pick(fields[1].split("/"), index, expected, fields[1])
    transliteration = _pick(fields[2].split("/"), index, expected, fields[2]) or None
    morphology = _pick(fields[5].split("/"), index, expected, fields[5]) or None
    expanded = fields[11] if len(fields) > 11 else ""
    lemma_match = EXPANDED_LEMMA.search(expanded)
    return ParsedToken(
        corpus="hebrew_ot",
        text_type=record.text_type,
        book=record.book,
        chapter=record.chapter,
        verse=record.verse,
        word=record.word,
        ref=record.ref,
        ref_alt=record.alt_verse,
        surface=surface,
        normalized=normalized_consonants(surface),
        transliteration=transliteration,
        gloss=fields[3],
        strong_base=base,
        strong_disambig=disambiguation,
        lemma=lemma_match.group(1) if lemma_match else None,
        morphology=morphology,
        corpus_section=corpus_section(record.book, "hebrew_ot"),
        source_file=source_file,
        source_line=source_line,
    )
