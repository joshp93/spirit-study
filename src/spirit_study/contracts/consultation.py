"""Consultation contracts for the async second-opinion channel."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.blackboard import Question


class Consultation(BaseModel):
    """A resolved debate about a question posted to the blackboard."""

    model_config = ConfigDict(frozen=True)

    consultation_id: str
    question_id: str
    participants: list[str] = Field(min_length=1)
    model_profiles: list[str] = Field(min_length=1)
    panel_runner: str = "unknown"
    transcript: list[dict[str, str]] = Field(default_factory=list)
    conclusion: str
    confidence: Literal["high", "medium", "low"]
    dissent: list[str] = Field(default_factory=list)


class PanelRequest(BaseModel):
    """One bounded panel debate."""

    model_config = ConfigDict(frozen=True)

    question: Question
    max_turns: int = Field(ge=1)
    max_tokens: int = Field(ge=1)


class PanelResult(BaseModel):
    """The panel's structured answer."""

    model_config = ConfigDict(frozen=True)

    participants: list[str] = Field(min_length=1)
    model_profiles: list[str] = Field(min_length=1)
    transcript: list[dict[str, str]] = Field(default_factory=list)
    conclusion: str
    confidence: Literal["high", "medium", "low"]
    dissent: list[str] = Field(default_factory=list)
