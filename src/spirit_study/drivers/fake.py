"""The offline fake driver: deterministic, no network calls."""

from __future__ import annotations

from datetime import UTC, datetime

from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.result import StudyResult
from spirit_study.drivers.result_builder import StageWindow, build_result
from spirit_study.pipeline.stages import StageOps


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


class FakeDriver:
    """Run stages 2–4 against the canned fake LLM."""

    name = "fake"

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute every pack, synthesise once and verify once."""
        ops = StageOps(
            ctx.run_id, ctx.spec, ctx.prompts, ctx.llm, ctx.blackboard,
            events=ctx.events,
        )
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

        return build_result(
            ctx,
            self.name,
            ops,
            definition,
            [verification],
            unresolved,
            analyst=StageWindow(started, analyst_done),
            synthesis=StageWindow(analyst_done, synthesis_done),
            verification=StageWindow(synthesis_done, verification_done),
        )
