"""Occurrence and passage contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Occurrence(BaseModel):
    """A single token matching an admitted lexeme."""

    model_config = ConfigDict(frozen=True)

    occ_id: str
    lexeme_key: str
    strong_base: str
    editor_sense_hint: str | None = None
    text_type: str
    book_osis: str
    chapter: int
    verse: int
    word_index: int
    ref_eng: str
    surface: str
    normalized: str
    transliteration: str | None = None
    gloss: str
    morphology: str | None = None
    corpus_section: str
    source_file: str
    source_line: int


class Passage(BaseModel):
    """A deduplicated context window built from clause and sentence boundaries."""

    model_config = ConfigDict(frozen=True)

    passage_id: str
    corpus: Literal["hebrew_ot", "greek_nt"]
    book_osis: str
    start_ref: str
    end_ref: str
    clause_ids: list[str] = Field(default_factory=list)
    context_source: Literal["macula", "fallback"]
    text: str
    token_span: tuple[int, int] | None = None
    token_count: int = 0
    occurrence_ids: list[str] = Field(default_factory=list)
