"""The driver seam: everything a driver needs and nothing more."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from spirit_study.contracts.blackboard import BlackboardProtocol
from spirit_study.contracts.events import EventSink
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMClient
from spirit_study.contracts.prompts import PromptSource
from spirit_study.contracts.result import StudyResult
from spirit_study.contracts.run import Pack


@dataclass(frozen=True)
class DriverContext:
    """Shared inputs handed to every driver."""

    run_id: str
    run_dir: Path
    spec: LexemeSpec
    blackboard_path: Path
    packs: list[Pack]
    prompts: PromptSource
    llm: LLMClient
    blackboard: BlackboardProtocol
    seed: int = 0
    consult_deadline_seconds: float = 0.0
    events: EventSink | None = None


class StudyDriver(Protocol):
    """Control flow for stages 2–4 of a study run."""

    name: str

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute the study and return its assembled result."""
        ...
