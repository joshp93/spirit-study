"""Study result contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.definition import Definition
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.verification import Verification


class Usage(BaseModel):
    """Token usage accumulated by a stage or a run."""

    model_config = ConfigDict(frozen=True)

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0


class StageRecord(BaseModel):
    """Timing and usage for one pipeline stage."""

    model_config = ConfigDict(frozen=True)

    stage: str
    started_at: datetime
    finished_at: datetime
    usage: Usage = Field(default_factory=Usage)


class StudyResult(BaseModel):
    """The assembled output of a study run."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    driver: str
    spec: LexemeSpec
    occurrence_count: int
    definitions: list[Definition] = Field(default_factory=list)
    verification_rounds: list[Verification] = Field(default_factory=list)
    unresolved_disputes: list[str] = Field(default_factory=list)
    stages: list[StageRecord] = Field(default_factory=list)
    usage_total: Usage = Field(default_factory=Usage)
    human_reviewed: bool = False
