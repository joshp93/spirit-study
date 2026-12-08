"""The consultation service: claim questions, run a panel, write the answer back."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol

from pydantic import ValidationError

from spirit_study.consult.policy import ConsultationPolicy
from spirit_study.contracts.blackboard import (
    BlackboardEntry,
    BlackboardProtocol,
    Question,
)
from spirit_study.contracts.consultation import (
    Consultation,
    PanelRequest,
    PanelResult,
)
from spirit_study.contracts.events import EventSink


class PanelRunner(Protocol):
    """A bounded multi-agent panel."""

    def run(self, request: PanelRequest) -> PanelResult:
        """Debate one question and return the structured result."""
        ...


@dataclass(frozen=True)
class ConsultationOutcome:
    """One question that the service answered."""

    question_entry: BlackboardEntry
    consultation_entry: BlackboardEntry
    result: PanelResult


def _question(entry: BlackboardEntry) -> Question | None:
    """Parse a question payload, ignoring malformed entries."""
    try:
        return Question.model_validate(entry.payload)
    except ValidationError:
        return None


def pending_question_ids(blackboard: BlackboardProtocol) -> list[str]:
    """Return questions that are still open or being investigated."""
    return [
        entry.entry_id
        for entry in blackboard.entries(kind="question")
        if entry.status in {"open", "investigating"}
    ]


def wait_for_consultations(
    blackboard: BlackboardProtocol,
    deadline_seconds: float,
    poll_seconds: float = 0.5,
) -> list[str]:
    """Wait up to a deadline for outstanding questions and return the unresolved IDs."""
    if deadline_seconds <= 0:
        return pending_question_ids(blackboard)
    deadline = time.monotonic() + deadline_seconds
    while True:
        blackboard.expire_leases()
        pending = pending_question_ids(blackboard)
        if not pending or time.monotonic() >= deadline:
            return pending
        time.sleep(poll_seconds)


class ConsultationService:
    """Poll the blackboard, apply the policy and run the panel."""

    def __init__(
        self,
        blackboard: BlackboardProtocol,
        runner: PanelRunner,
        policy: ConsultationPolicy | None = None,
        agent_id: str = "consultation-service",
        panel_runner: str | None = None,
        events: EventSink | None = None,
    ):
        self.blackboard = blackboard
        self.runner = runner
        self.policy = policy or ConsultationPolicy()
        self.agent_id = agent_id
        self.events = events
        self.panel_runner = panel_runner or str(getattr(runner, "name", type(runner).__name__))

    def _emit(self, kind: str, **data: object) -> None:
        """Report one consultation event when a sink is configured."""
        if self.events is not None:
            self.events.emit(kind, **data)

    def _open_questions(self) -> list[tuple[BlackboardEntry, Question]]:
        """Return open questions with parsed payloads."""
        parsed: list[tuple[BlackboardEntry, Question]] = []
        for entry in sorted(
            self.blackboard.entries(kind="question", status="open"),
            key=lambda item: (item.created_at, item.entry_id),
        ):
            question = _question(entry)
            if question is not None:
                parsed.append((entry, question))
        return parsed

    def _consultation_count(self) -> int:
        """Return how many consultation attempts this run has made."""
        return len(self.blackboard.entries(kind="consultation"))

    def has_eligible_questions(self) -> bool:
        """Return whether any open question may be escalated."""
        if not self.policy.can_start(self._consultation_count()):
            return False
        return any(
            self.policy.should_escalate(question) for _entry, question in self._open_questions()
        )

    def process_once(self) -> ConsultationOutcome | None:
        """Claim and answer at most one eligible question."""
        self.blackboard.expire_leases()
        if not self.policy.can_start(self._consultation_count()):
            return None
        for entry, question in self._open_questions():
            if not self.policy.should_escalate(question):
                continue
            if not self.blackboard.claim(entry.entry_id, self.agent_id, self.policy.lease_seconds):
                continue
            self._emit(
                "consultation_start",
                question_id=question.question_id,
                complexity=question.complexity,
            )
            try:
                result = self.runner.run(
                    PanelRequest(
                        question=question,
                        max_turns=self.policy.max_turns,
                        max_tokens=self.policy.max_tokens,
                    )
                )
            except Exception as exc:  # noqa: BLE001 - the error is recorded on the board
                self._emit(
                    "consultation_error",
                    question_id=question.question_id,
                    error=str(exc),
                )
                error_entry = self.blackboard.add(
                    f"consultation-error:{question.question_id}",
                    "decision",
                    self.agent_id,
                    {"question_id": question.question_id, "error": str(exc)},
                    parent_id=entry.entry_id,
                )
                self.blackboard.resolve(error_entry.entry_id, {})
                self.blackboard.abandon(entry.entry_id, str(exc))
                return None

            consultation = Consultation(
                consultation_id=f"consultation:{question.question_id}",
                question_id=question.question_id,
                participants=result.participants,
                model_profiles=result.model_profiles,
                panel_runner=self.panel_runner,
                transcript=result.transcript,
                conclusion=result.conclusion,
                confidence=result.confidence,
                dissent=result.dissent,
            )
            consultation_entry = self.blackboard.add(
                consultation.consultation_id,
                "consultation",
                self.agent_id,
                consultation.model_dump(mode="json"),
                parent_id=entry.entry_id,
                model_profile="panel",
            )
            self.blackboard.resolve(consultation_entry.entry_id, {})
            question_entry = self.blackboard.resolve(
                entry.entry_id,
                {"consultation_entry_id": consultation_entry.entry_id},
            )
            self._emit(
                "consultation_end",
                question_id=question.question_id,
                conclusion=result.conclusion,
                confidence=result.confidence,
            )
            return ConsultationOutcome(question_entry, consultation_entry, result)
        return None

    def run_until_idle(
        self,
        max_seconds: float = 300.0,
        idle_seconds: float = 5.0,
        poll_seconds: float = 0.5,
        stop_event: threading.Event | None = None,
    ) -> list[ConsultationOutcome]:
        """Process eligible questions until idle or the stop event is set."""
        deadline = time.monotonic() + max_seconds
        last_activity = time.monotonic()
        outcomes: list[ConsultationOutcome] = []
        while time.monotonic() < deadline:
            if stop_event is not None and stop_event.is_set():
                break
            outcome = self.process_once()
            if outcome is not None:
                outcomes.append(outcome)
                last_activity = time.monotonic()
                continue
            if self.has_eligible_questions():
                time.sleep(poll_seconds)
                continue
            if stop_event is not None:
                time.sleep(poll_seconds)
                continue
            if time.monotonic() - last_activity >= idle_seconds:
                break
            time.sleep(poll_seconds)
        return outcomes
