"""Analyst finding contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EvidenceRef(BaseModel):
    """A citation supporting a claim."""

    model_config = ConfigDict(frozen=True)

    kind: Literal[
        "occurrence",
        "passage",
        "clause",
        "aggregate",
        "external",
        "consultation",
    ]
    ref: str
    quote: str | None = None


class Finding(BaseModel):
    """One structured observation written to the blackboard."""

    model_config = ConfigDict(frozen=True)

    finding_id: str
    analyst: str
    claim: str
    evidence: list[EvidenceRef] = Field(min_length=1)
    confidence: Literal["high", "medium", "low"]
    method: Literal["sql-count", "llm-interpretation", "hybrid"]
    stats: dict[str, float | str] | None = None
    caveats: list[str] = Field(default_factory=list)
