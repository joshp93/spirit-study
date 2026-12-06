"""Mutable study state shared by the CrewAI tools and the driver."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.verification import Verification
from spirit_study.pipeline.stages import StageOps


@dataclass
class StudySession:
    """Stage results collected while CrewAI runs the study.

    Attributes:
        ops: Shared stage operations backed by the run's LLM and blackboard.
        findings_by_pack: Findings recorded for each pack.
        definition: Most recently synthesised definition.
        verification: Most recently recorded verification verdict.
        unresolved: Questions still unanswered at the consultation deadline.
        synthesis_finished_at: When the first synthesis completed.
        verification_finished_at: When the latest verification completed.
    """

    ops: StageOps
    findings_by_pack: dict[str, list[Finding]] = field(default_factory=dict)
    definition: Definition | None = None
    verification: Verification | None = None
    unresolved: list[str] = field(default_factory=list)
    synthesis_finished_at: datetime | None = None
    verification_finished_at: datetime | None = None

    def record_findings(self, pack_id: str, findings: list[Finding]) -> None:
        """Store the findings produced for one pack.

        Args:
            pack_id: The pack the findings belong to.
            findings: Findings returned by the analyst stage.
        """
        self.findings_by_pack[pack_id] = list(findings)

    def findings(self) -> list[Finding]:
        """Return every recorded finding in pack order.

        Returns:
            Findings flattened by ascending pack ID.
        """
        return [
            finding
            for pack_id in sorted(self.findings_by_pack)
            for finding in self.findings_by_pack[pack_id]
        ]
