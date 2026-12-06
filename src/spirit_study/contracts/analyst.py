"""Analyst input and output contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.blackboard import Question
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.occurrence import Occurrence, Passage


class AnalystInput(BaseModel):
    """Everything one analyst receives for one pack."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    pack_id: str
    spec: LexemeSpec
    passages: list[Passage] = Field(default_factory=list)
    occurrences: list[Occurrence] = Field(default_factory=list)
    instructions: str
    prompt: str
    prompt_hash: str


class AnalystOutput(BaseModel):
    """The structured result of one analyst call."""

    model_config = ConfigDict(frozen=True)

    findings: list[Finding] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
