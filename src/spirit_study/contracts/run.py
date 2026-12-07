"""Prepared-run contracts: packs, prompt records and the run manifest."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.occurrence import Occurrence, Passage


class Pack(BaseModel):
    """One analyst work unit, frozen before the driver starts."""

    model_config = ConfigDict(frozen=True)

    pack_id: str
    token_count: int
    passages: list[Passage] = Field(default_factory=list)
    occurrences: list[Occurrence] = Field(default_factory=list)


class PackSummary(BaseModel):
    """A manifest-level description of one pack."""

    model_config = ConfigDict(frozen=True)

    pack_id: str
    token_count: int
    passage_count: int
    occurrence_count: int
    prompt_chars: int = 0


class PromptRecord(BaseModel):
    """A prompt template or rendered prompt recorded in the run manifest."""

    model_config = ConfigDict(frozen=True)

    name: str
    version: str
    template_hash: str
    rendered_hash: str | None = None
    path: str | None = None


class RunManifest(BaseModel):
    """The frozen description of a prepared run."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["p4"] = "p4"
    run_id: str
    created_at: datetime
    spec: LexemeSpec
    spec_hash: str
    packs_hash: str
    packs: list[PackSummary] = Field(default_factory=list)
    prompts: list[PromptRecord] = Field(default_factory=list)
    occurrence_count: int
    seed: int = 0
    notes: list[str] = Field(default_factory=list)
