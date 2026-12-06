"""Prompt template and registry contracts."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict


class RenderedPrompt(BaseModel):
    """A rendered prompt and its stable content hash."""

    model_config = ConfigDict(frozen=True)

    name: str
    version: str
    template: str
    text: str
    content_hash: str


class PromptSource(Protocol):
    """A source of versioned, renderable prompts."""

    def render(self, name: str, variables: dict[str, str]) -> RenderedPrompt:
        """Render a named template with variables."""
        ...

    def names(self) -> list[str]:
        """Return the available template names."""
        ...
