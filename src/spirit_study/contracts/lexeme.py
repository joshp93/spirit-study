"""Lexeme specification contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LexemeRef(BaseModel):
    """A single lexeme admitted to the study."""

    model_config = ConfigDict(frozen=True)

    key: str
    lang: Literal["he", "arc", "grc"]
    strong_base: str
    lemma_pointed: str
    lemma_normalized: str
    transliteration: str
    glosses: list[str]
    rationale: str


class ExcludedNeighbour(BaseModel):
    """A near-neighbour deliberately excluded from the study."""

    model_config = ConfigDict(frozen=True)

    strong: str
    lemma_normalized: str
    gloss: str
    overlap_risk: Literal["high", "medium", "low"]
    why: str


class LexemeSpec(BaseModel):
    """The frozen scope of a study run."""

    model_config = ConfigDict(frozen=True)

    spec_id: str
    question: str
    lexemes: list[LexemeRef] = Field(min_length=1)
    excluded: list[ExcludedNeighbour] = Field(default_factory=list)
    corpora: list[Literal["hebrew_ot", "aramaic_ot", "greek_nt"]] = Field(min_length=1)
    sense_policy: Literal["include_all"] = "include_all"
    scope_decisions: list[str] = Field(default_factory=list)
    approved_by_human: bool = False
    approved_at: datetime | None = None
    content_hash: str | None = None
