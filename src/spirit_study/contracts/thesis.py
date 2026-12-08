"""Contracts for the auditable thesis document."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.result import Usage

SupportKind = Literal[
    "finding",
    "definition",
    "consultation",
    "verification",
    "panel",
]


class ThesisSupport(BaseModel):
    """One recorded object that supports a thesis claim."""

    model_config = ConfigDict(frozen=True)

    kind: SupportKind
    ref: str


class ThesisClaim(BaseModel):
    """One auditable statement in the thesis."""

    model_config = ConfigDict(frozen=True)

    claim_id: str
    statement: str
    support: list[ThesisSupport] = Field(min_length=1)


class ThesisSection(BaseModel):
    """A prose section that cites thesis claims."""

    model_config = ConfigDict(frozen=True)

    heading: str
    body: str
    claim_ids: list[str] = Field(default_factory=list)


class Thesis(BaseModel):
    """A thesis that may only restate recorded findings and conclusions."""

    model_config = ConfigDict(frozen=True)

    thesis_id: str
    title: str
    abstract: str
    claims: list[ThesisClaim] = Field(min_length=1)
    sections: list[ThesisSection] = Field(min_length=1)
    limitations: list[str] = Field(default_factory=list)
    dissent: list[str] = Field(default_factory=list)


class ThesisRecord(BaseModel):
    """A thesis plus the provenance of the writing call."""

    model_config = ConfigDict(frozen=True)

    thesis: Thesis
    run_id: str
    generated_at: datetime
    model_profile: str | None = None
    usage: Usage = Field(default_factory=Usage)
