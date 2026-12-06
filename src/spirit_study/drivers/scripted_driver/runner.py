"""Run stages 2-4 with asyncio and no orchestration framework."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.result import StageRecord, StudyResult
from spirit_study.contracts.run import Pack
from spirit_study.contracts.verification import Verification
from spirit_study.pipeline.stages import StageOps

DEFAULT_MAX_CONCURRENCY = 3
DEFAULT_MAX_ROUNDS = 2


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


def _feedback(verification: Verification) -> str:
    """Format blocking issues for a synthesis revision."""
    return "\n".join(f"- {issue}" for issue in verification.blocking_issues)


class ScriptedDriver:
    """Execute analysts concurrently, then synthesise and verify."""

    name = "scripted"

    def __init__(
        self,
        max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
        max_rounds: int = DEFAULT_MAX_ROUNDS,
    ):
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        if max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")
        self.max_concurrency = max_concurrency
        self.max_rounds = max_rounds

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute every pack, synthesise, verify and revise if needed."""
        ops = StageOps(
            ctx.run_id, ctx.spec, ctx.prompts, ctx.llm, ctx.blackboard
        )
        started = _now()
        findings = await self._analyse(ops, ctx)
        analyst_done = _now()

        unresolved = await asyncio.to_thread(
            ops.wait_for_consultations, ctx.consult_deadline_seconds
        )
        definition = await asyncio.to_thread(ops.synthesise, findings)
        synthesis_done = _now()

        verification_rounds: list[Verification] = []
        for round_number in range(1, self.max_rounds + 1):
            verification = await asyncio.to_thread(
                ops.verify, definition, findings, round_number
            )
            verification_rounds.append(verification)
            if not verification.blocking_issues:
                break
            if round_number == self.max_rounds:
                break
            definition = await asyncio.to_thread(
                ops.synthesise,
                findings,
                _feedback(verification),
                round_number,
            )
        verification_done = _now()

        occurrence_ids = {
            occurrence.occ_id
            for pack in ctx.packs
            for occurrence in pack.occurrences
        }
        last_verification = verification_rounds[-1]
        stages = [
            StageRecord(
                stage="analyst",
                started_at=started,
                finished_at=analyst_done,
                usage=ops.usage_for("analyst"),
            ),
            StageRecord(
                stage="synthesis",
                started_at=analyst_done,
                finished_at=verification_done,
                usage=ops.usage_for("synthesis"),
            ),
            StageRecord(
                stage="verification",
                started_at=synthesis_done,
                finished_at=verification_done,
                usage=ops.usage_for("verification"),
            ),
        ]
        return StudyResult(
            run_id=ctx.run_id,
            driver=self.name,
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

    async def _analyse(self, ops: StageOps, ctx: DriverContext) -> list[Finding]:
        """Run every pack concurrently under a semaphore."""
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def analyse(pack: Pack) -> list[Finding]:
            async with semaphore:
                return await asyncio.to_thread(ops.analyse, pack)

        packs = sorted(ctx.packs, key=lambda item: item.pack_id)
        batches = await asyncio.gather(*(analyse(pack) for pack in packs))
        return [finding for batch in batches for finding in batch]
