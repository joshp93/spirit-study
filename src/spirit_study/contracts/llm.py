"""The model-call seam used by every driver and by the fake LLM."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.result import Usage

Task = Literal["analyst", "synthesis", "verification", "writer"]


class StreamingUnsupportedError(RuntimeError):
    """The client or provider cannot stream this request."""


class LLMMessage(BaseModel):
    """One chat message."""

    model_config = ConfigDict(frozen=True)

    role: Literal["system", "user", "assistant"]
    content: str


class LLMRequest(BaseModel):
    """A structured request; metadata lets the fake LLM stay deterministic."""

    model_config = ConfigDict(frozen=True)

    task: Task
    messages: list[LLMMessage] = Field(min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)
    response_format: Literal["json"] = "json"


class LLMResponse(BaseModel):
    """A model reply with usage accounting."""

    model_config = ConfigDict(frozen=True)

    text: str
    usage: Usage = Field(default_factory=Usage)
    model_profile: str | None = None


class LLMClient(Protocol):
    """A model client."""

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return one completion for a structured request."""
        ...
