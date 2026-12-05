"""Consultation contracts for the async second-opinion channel."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Consultation(BaseModel):
    """A resolved debate about a question posted to the blackboard."""

    model_config = ConfigDict(frozen=True)

    consultation_id: str
    question_id: str
    participants: list[str] = Field(min_length=1)
    model_profiles: list[str] = Field(min_length=1)
    transcript: list[dict[str, str]] = Field(default_factory=list)
    conclusion: str
    confidence: Literal["high", "medium", "low"]
