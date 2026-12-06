"""Parsed token and variant records."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedToken:
    """One morphologically tagged word from the base spine."""

    corpus: str
    text_type: str
    book: str
    chapter: int
    verse: int
    word: int
    ref: str
    ref_alt: str | None
    surface: str
    normalized: str
    transliteration: str | None
    gloss: str
    strong_base: str
    strong_disambig: str | None
    lemma: str | None
    morphology: str | None
    corpus_section: str
    source_file: str
    source_line: int

    @property
    def occ_key(self) -> str:
        """Return a stable key for the reading, including versification and text type."""
        alt = f"({self.ref_alt})" if self.ref_alt else ""
        return (
            f"{self.corpus}:{self.book}.{self.chapter}.{self.verse}{alt}"
            f"#{self.word:02d}:{self.text_type}"
        )

    @property
    def ref_org(self) -> str:
        """Return the Hebrew/org reference, which is the primary reference for Greek."""
        if self.corpus == "hebrew_ot" and self.ref_alt:
            return f"{self.book}.{self.ref_alt}"
        return self.ref

    def as_row(self) -> tuple[object, ...]:
        """Return the tuple expected by the token insert statement."""
        return (
            self.corpus,
            self.text_type,
            self.book,
            self.chapter,
            self.verse,
            self.word,
            self.ref,
            self.ref_alt,
            self.ref_org,
            self.surface,
            self.normalized,
            self.transliteration,
            self.gloss,
            self.strong_base,
            self.strong_disambig,
            self.lemma,
            self.morphology,
            self.corpus_section,
            self.source_file,
            self.source_line,
            self.occ_key,
        )


@dataclass(frozen=True)
class VariantReading:
    """A reading that TAGNT records outside the main token stream."""

    corpus: str
    book: str
    chapter: int
    verse: int
    word: int
    strong_base: str
    description: str
    editions: str | None
