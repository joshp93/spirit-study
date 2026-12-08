from __future__ import annotations

import json
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.consult.ag2_panel import participant_profiles
from spirit_study.consult.fake_panel import FakePanelRunner
from spirit_study.consult.policy import ConsultationPolicy
from spirit_study.consult.service import (
    ConsultationService,
    wait_for_consultations,
)
from spirit_study.contracts.blackboard import Question
from spirit_study.contracts.consultation import PanelRequest, PanelResult
from spirit_study.report.events import EventLog


class FailingRunner:
    """A panel that always fails."""

    def run(self, request: PanelRequest) -> PanelResult:
        raise RuntimeError("panel unavailable")


def make_board(tmp_path: Path) -> Blackboard:
    """Create an empty blackboard for one run."""
    return Blackboard(tmp_path / "blackboard.sqlite", run_id="run-1")


def add_question(
    board: Blackboard,
    question_id: str,
    *,
    complexity: str = "high",
    confidence: str = "high",
    disagreement: bool = False,
) -> None:
    """Add one question entry."""
    question = Question(
        question_id=question_id,
        complexity=complexity,  # type: ignore[arg-type]
        why_it_matters="Test question",
        confidence=confidence,  # type: ignore[arg-type]
        disagreement=disagreement,
    )
    board.add(
        f"question:{question_id}",
        "question",
        "analyst",
        question.model_dump(mode="json"),
    )


def test_panel_roles_are_configurable() -> None:
    assert participant_profiles(
        {
            "verification": "evidence-model",
            "synthesis": "synthesis-model",
            "devil_advocate": "challenge-model",
        }
    ) == (
        ("evidence-check", "evidence-model"),
        ("synthesis-view", "synthesis-model"),
        ("devils-advocate", "challenge-model"),
    )


def test_policy_escalation_rules() -> None:
    policy = ConsultationPolicy()
    assert not policy.should_escalate(
        Question(
            question_id="b",
            complexity="low",
            why_it_matters="x",
            confidence="high",
        )
    )
    assert policy.should_escalate(
        Question(
            question_id="c",
            complexity="low",
            why_it_matters="x",
            confidence="low",
        )
    )
    assert policy.should_escalate(
        Question(
            question_id="d",
            complexity="low",
            why_it_matters="x",
            confidence="high",
            disagreement=True,
        )
    )


def test_service_resolves_one_question(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1")
    service = ConsultationService(board, FakePanelRunner())
    outcome = service.process_once()
    assert outcome is not None
    assert outcome.question_entry.status == "resolved"
    assert outcome.consultation_entry.kind == "consultation"
    assert outcome.result.participants == [
        "gemini-flash",
        "deepseek-pro",
        "qwen-max",
    ]
    assert board.get("question:q1").payload["consultation_entry_id"] == ("consultation:q1")
    consultation = board.get("consultation:q1")
    assert consultation is not None
    assert consultation.status == "resolved"
    assert consultation.payload["conclusion"]
    assert consultation.payload["panel_runner"] == "fake"
    board.close()


def test_ineligible_question_stays_open(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1", complexity="low", confidence="high")
    service = ConsultationService(board, FakePanelRunner())
    assert service.process_once() is None
    assert board.get("question:q1").status == "open"
    board.close()


def test_max_questions_bound(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1")
    add_question(board, "q2")
    service = ConsultationService(
        board, FakePanelRunner(), ConsultationPolicy(max_questions_per_run=1)
    )
    assert service.process_once() is not None
    assert service.process_once() is None
    assert board.get("question:q1").status == "resolved"
    assert board.get("question:q2").status == "open"
    board.close()


def test_lease_blocks_duplicate_work_and_expires(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1")
    board.claim("question:q1", "other-worker", 60)
    service = ConsultationService(board, FakePanelRunner())
    assert service.process_once() is None
    assert board.get("question:q1").status == "investigating"
    board.release("question:q1")
    assert service.process_once() is not None
    board.close()


def test_panel_failure_abandons_question(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1")
    service = ConsultationService(board, FailingRunner())
    assert service.process_once() is None
    assert board.get("question:q1").status == "abandoned"
    error = board.get("consultation-error:q1")
    assert error is not None
    assert error.payload["error"] == "panel unavailable"
    board.close()


def test_wait_for_consultations_returns_unresolved(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1")
    assert wait_for_consultations(board, 0.01, poll_seconds=0.001) == ["question:q1"]
    board.resolve("question:q1", {})
    assert wait_for_consultations(board, 0.01, poll_seconds=0.001) == []
    board.close()


def test_service_emits_consultation_events(tmp_path: Path) -> None:
    board = make_board(tmp_path)
    add_question(board, "q1")
    log = EventLog(tmp_path / "events.jsonl", echo=False)
    service = ConsultationService(board, FakePanelRunner(), events=log)
    assert service.process_once() is not None
    log.close()
    kinds = [
        json.loads(line)["kind"]
        for line in (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert "consultation_start" in kinds
    assert "consultation_end" in kinds
    board.close()
