"""Assemble the common study artefact from driver stage outputs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from spirit_study.contracts.definition import Definition
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.result import StageRecord, StudyResult
from spirit_study.contracts.verification import Verification
from spirit_study.pipeline.stages import StageOps


@dataclass(frozen=True)
class StageWindow:
    """Wall-clock bounds for one stage."""

    started_at: datetime
    finished_at: datetime


def build_result(
    ctx: DriverContext,
    driver_name: str,
    ops: StageOps,
    definition: Definition,
    verification_rounds: list[Verification],
    unresolved: list[str],
    *,
    analyst: StageWindow,
    synthesis: StageWindow,
    verification: StageWindow,
) -> StudyResult:
    """Assemble the shared result shape for a driver.

    Args:
        ctx: The driver context for the run.
        driver_name: Name recorded on the result.
        ops: Stage operations holding the usage ledger.
        definition: The final synthesised definition.
        verification_rounds: Verification results in order.
        unresolved: Questions that remained unanswered at the consultation deadline.
        analyst: Analyst stage bounds.
        synthesis: Synthesis stage bounds.
        verification: Verification stage bounds.

    Returns:
        A validated study result ready to persist.

    Raises:
        ValueError: No verification round was supplied.
    """
    if not verification_rounds:
        raise ValueError("a study result needs at least one verification round")
    occurrence_ids = {
        occurrence.occ_id
        for pack in ctx.packs
        for occurrence in pack.occurrences
    }
    last_verification = verification_rounds[-1]
    stages = [
        StageRecord(
            stage="analyst",
            started_at=analyst.started_at,
            finished_at=analyst.finished_at,
            usage=ops.usage_for("analyst"),
        ),
        StageRecord(
            stage="synthesis",
            started_at=synthesis.started_at,
            finished_at=synthesis.finished_at,
            usage=ops.usage_for("synthesis"),
        ),
        StageRecord(
            stage="verification",
            started_at=verification.started_at,
            finished_at=verification.finished_at,
            usage=ops.usage_for("verification"),
        ),
    ]
    return StudyResult(
        run_id=ctx.run_id,
        driver=driver_name,
        spec=ctx.spec,
        occurrence_count=len(occurrence_ids),
        definitions=[definition],
        verification_rounds=verification_rounds,
        unresolved_disputes=(
            list(last_verification.blocking_issues) + unresolved
        ),
        stages=stages,
        usage_total=ops.usage,
        human_reviewed=False,
    )
