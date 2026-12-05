"""The driver seam: everything a driver needs and nothing more."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.result import StudyResult


@dataclass(frozen=True)
class DriverContext:
    """Shared inputs handed to every driver."""

    run_id: str
    run_dir: Path
    spec: LexemeSpec
    blackboard_path: Path


class StudyDriver(Protocol):
    """Control flow for stages 2–4 of a study run."""

    name: str

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute the study and return its assembled result."""
        ...
