"""Synthesised definition contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Definition(BaseModel):
    """A candidate definition of the lexeme's usage."""

    model_config = ConfigDict(frozen=True)

    definition_id: str
    sense_label: str
    statement: str
    scope: Literal["all", "hebrew_ot", "aramaic_ot", "greek_nt", "corpus_specific"]
    supporting_findings: list[str] = Field(min_length=1)
    supporting_occurrences: list[str] = Field(min_length=1)
    supporting_consultations: list[str] = Field(default_factory=list)
    alternatives_considered: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    source: Literal["induced", "editorial_comparison", "consultation"] = "induced"
