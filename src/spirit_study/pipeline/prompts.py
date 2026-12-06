"""Versioned prompt templates and deterministic rendering."""

from __future__ import annotations

import hashlib
from pathlib import Path
from string import Template

from spirit_study.contracts.prompts import RenderedPrompt
from spirit_study.contracts.run import PromptRecord

DEFAULT_PROMPT_DIR = Path(__file__).with_name("prompts")


def prompt_hash(text: str) -> str:
    """Return the SHA-256 hex digest of a prompt body."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class PromptRegistry:
    """Load prompt templates from a directory and render them safely."""

    def __init__(self, directory: Path | None = None):
        self.directory = Path(directory or DEFAULT_PROMPT_DIR)
        if not self.directory.exists():
            raise FileNotFoundError(f"prompt directory not found: {self.directory}")
        self._templates = {
            path.stem: path.read_text(encoding="utf-8")
            for path in sorted(self.directory.glob("*.md"))
        }

    def names(self) -> list[str]:
        """Return the available template names."""
        return sorted(self._templates)

    def template_hash(self, name: str) -> str:
        """Return the hash of the unrendered template."""
        return prompt_hash(self._templates[name])

    def render(self, name: str, variables: dict[str, str]) -> RenderedPrompt:
        """Render a template with variables and hash the result."""
        if name not in self._templates:
            raise KeyError(f"unknown prompt: {name}")
        template = self._templates[name]
        text = Template(template).substitute(variables)
        return RenderedPrompt(
            name=name,
            version=self.template_hash(name)[:12],
            template=template,
            text=text,
            content_hash=prompt_hash(text),
        )

    def records(self) -> list[PromptRecord]:
        """Return one record per template."""
        return [
            PromptRecord(
                name=name,
                version=self.template_hash(name)[:12],
                template_hash=self.template_hash(name),
                path=f"{name}.md",
            )
            for name in self.names()
        ]

    def copy_to(self, destination: Path) -> list[PromptRecord]:
        """Copy the templates to a run directory and return their records."""
        destination.mkdir(parents=True, exist_ok=True)
        records: list[PromptRecord] = []
        for name in self.names():
            template = self._templates[name]
            target = destination / f"{name}.md"
            target.write_text(template, encoding="utf-8")
            records.append(
                PromptRecord(
                    name=name,
                    version=prompt_hash(template)[:12],
                    template_hash=prompt_hash(template),
                    path=target.name,
                )
            )
        return records
