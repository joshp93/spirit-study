"""The offline fake driver: deterministic, no network calls."""

from __future__ import annotations

from datetime import UTC, datetime

from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.result import StageRecord, StudyResult
from spirit_study.pipeline.stages import StageOps


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


class FakeDriver:
    """Run stages 2–4 against the canned fake LLM."""

    name = "fake"

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute every pack, synthesise once and verify once."""
        ops = StageOps(ctx.run_id, ctx.spec, ctx.prompts, ctx.llm, ctx.blackboard)
        started = _now()
        findings = []
        for pack in sorted(ctx.packs, key=lambda item: item.pack_id):
            findings.extend(ops.analyse(pack))
        analyst_done = _now()

        unresolved = ops.wait_for_consultations(ctx.consult_deadline_seconds)
        definition = ops.synthesise(findings)
        synthesis_done = _now()

        verification = ops.verify(definition, findings, 1)
        verification_done = _now()

        occurrence_ids = {
            occurrence.occ_id
            for pack in ctx.packs
            for occurrence in pack.occurrences
        }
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
                finished_at=synthesis_done,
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
            verification_rounds=[verification],
            unresolved_disputes=list(verification.blocking_issues) + unresolved,
            stages=stages,
            usage_total=ops.usage,
            human_reviewed=False,
        )
