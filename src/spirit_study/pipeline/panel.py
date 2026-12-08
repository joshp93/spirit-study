"""Run and persist the post-driver definition panel."""

from __future__ import annotations

import json
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.consult.final_panel import FinalPanelRunner
from spirit_study.contracts.consultation import Consultation
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.panel import (
    DefinitionReviewRequest,
    FinalPanelResult,
    PanelReview,
)
from spirit_study.contracts.run import RunManifest
from spirit_study.pipeline.assemble import load_result


def load_findings(board: Blackboard) -> list[Finding]:
    """Return every finding recorded on the blackboard."""
    return [Finding.model_validate(entry.payload) for entry in board.entries(kind="finding")]


def load_consultations(board: Blackboard) -> list[Consultation]:
    """Return every resolved consultation recorded on the blackboard."""
    return [
        Consultation.model_validate(entry.payload) for entry in board.entries(kind="consultation")
    ]


def build_review_request(
    run_dir: Path,
    *,
    max_turns: int = 8,
    max_tokens: int = 4000,
) -> DefinitionReviewRequest:
    """Build the final-panel input from a completed run."""
    result = load_result(Path(run_dir) / "result.json")
    manifest = RunManifest.model_validate_json(
        (Path(run_dir) / "run.json").read_text(encoding="utf-8")
    )
    board = Blackboard(Path(run_dir) / "blackboard.sqlite", run_id=manifest.run_id)
    try:
        findings = load_findings(board)
        consultations = load_consultations(board)
    finally:
        board.close()
    return DefinitionReviewRequest(
        definition=result.definitions[-1],
        findings=findings,
        consultations=consultations,
        verification_rounds=list(result.verification_rounds),
        unresolved=list(result.unresolved_disputes),
        max_turns=max_turns,
        max_tokens=max_tokens,
    )


def run_panel(
    run_dir: Path,
    runner: FinalPanelRunner,
    *,
    max_turns: int = 8,
    max_tokens: int = 4000,
) -> PanelReview:
    """Review the final definition and write ``panel.json``."""
    request = build_review_request(run_dir, max_turns=max_turns, max_tokens=max_tokens)
    result: FinalPanelResult = runner.review(request)
    review = PanelReview(
        panel_id=f"panel:{request.definition.definition_id}",
        definition_id=request.definition.definition_id,
        participants=result.participants,
        model_profiles=result.model_profiles,
        transcript=result.transcript,
        verdict=result.verdict,
        confidence=result.confidence,
        concerns=result.concerns,
        dissent=result.dissent,
        summary=result.summary,
    )
    (Path(run_dir) / "panel.json").write_text(
        json.dumps(review.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return review


def load_panel(run_dir: Path) -> PanelReview | None:
    """Load ``panel.json`` when the run has been reviewed."""
    path = Path(run_dir) / "panel.json"
    if not path.exists():
        return None
    return PanelReview.model_validate_json(path.read_text(encoding="utf-8"))
