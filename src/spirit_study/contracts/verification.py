"""Verification contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CitationCheck(BaseModel):
    """The result of resolving one citation."""

    model_config = ConfigDict(frozen=True)

    ref: str
    resolved: bool
    note: str | None = None


class ClaimCheck(BaseModel):
    """The verifier's verdict on one finding or definition."""

    model_config = ConfigDict(frozen=True)

    target_kind: Literal["finding", "definition"]
    target_id: str
    verdict: Literal["supported", "partially_supported", "refuted", "unverifiable"]
    reason: str
    citation_checks: list[CitationCheck] = Field(default_factory=list)


class Verification(BaseModel):
    """One verification round."""

    model_config = ConfigDict(frozen=True)

    round: int
    verifier_context_id: str
    checks: list[ClaimCheck] = Field(default_factory=list)
    blocking_issues: list[str] = Field(default_factory=list)
    summary: str
