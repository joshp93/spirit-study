"""Contracts for the post-driver definition panel."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.consultation import Consultation
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.verification import Verification

Verdict = Literal["accept", "accept_with_concerns", "revise", "reject"]


class DefinitionReviewRequest(BaseModel):
    """Everything the final panel may use to review a definition."""

    model_config = ConfigDict(frozen=True)

    definition: Definition
    findings: list[Finding] = Field(default_factory=list)
    consultations: list[Consultation] = Field(default_factory=list)
    verification_rounds: list[Verification] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    max_turns: int = Field(ge=1, default=8)
    max_tokens: int = Field(ge=1, default=4000)


class FinalPanelResult(BaseModel):
    """The structured result of one definition review."""

    model_config = ConfigDict(frozen=True)

    participants: list[str] = Field(min_length=1)
    model_profiles: list[str] = Field(min_length=1)
    transcript: list[dict[str, str]] = Field(default_factory=list)
    verdict: Verdict
    confidence: Literal["high", "medium", "low"]
    concerns: list[str] = Field(default_factory=list)
    dissent: list[str] = Field(default_factory=list)
    summary: str


class PanelReview(BaseModel):
    """A persisted final-panel review of one definition."""

    model_config = ConfigDict(frozen=True)

    panel_id: str
    definition_id: str
    participants: list[str] = Field(min_length=1)
    model_profiles: list[str] = Field(min_length=1)
    transcript: list[dict[str, str]] = Field(default_factory=list)
    verdict: Verdict
    confidence: Literal["high", "medium", "low"]
    concerns: list[str] = Field(default_factory=list)
    dissent: list[str] = Field(default_factory=list)
    summary: str
