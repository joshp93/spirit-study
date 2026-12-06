"""Escalation rules for the consultation service."""

from __future__ import annotations

from dataclasses import dataclass

from spirit_study.contracts.blackboard import Question


@dataclass(frozen=True)
class ConsultationPolicy:
    """Bounds and triggers for consultation."""

    max_questions_per_run: int = 5
    max_turns: int = 6
    max_tokens: int = 4000
    lease_seconds: int = 120
    escalate_complexities: frozenset[str] = frozenset({"high"})

    def should_escalate(self, question: Question) -> bool:
        """Return whether a question is worth a panel debate."""
        return (
            question.complexity in self.escalate_complexities
            or question.confidence == "low"
            or question.disagreement
        )

    def can_start(self, consultations_so_far: int) -> bool:
        """Return whether the run has consultation budget left."""
        return consultations_so_far < self.max_questions_per_run
