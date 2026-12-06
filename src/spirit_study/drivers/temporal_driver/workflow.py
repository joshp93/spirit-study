"""Durable workflow that fans out analysts and drives synthesis and verification."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

from spirit_study.drivers.temporal_driver.messages import (
    ANALYSE_PACK,
    AWAIT_CONSULTATIONS,
    SYNTHESISE,
    VERIFY,
    AnalysePackRequest,
    AnalysePackResult,
    AwaitConsultationsRequest,
    AwaitConsultationsResult,
    StageBounds,
    StudyWorkflowRequest,
    StudyWorkflowResult,
    SynthesiseRequest,
    SynthesiseResult,
    UsagePayload,
    VerifyRequest,
    VerifyResult,
)

ACTIVITY_TIMEOUT = timedelta(minutes=30)
ACTIVITY_RETRY = RetryPolicy(maximum_attempts=3)


def _zero_usage() -> UsagePayload:
    """Return an empty usage payload."""
    return {
        "calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "estimated_cost_usd": 0.0,
    }


def _add_usage(left: UsagePayload, right: UsagePayload) -> UsagePayload:
    """Return the sum of two usage payloads."""
    return {
        "calls": left["calls"] + right["calls"],
        "input_tokens": left["input_tokens"] + right["input_tokens"],
        "output_tokens": left["output_tokens"] + right["output_tokens"],
        "estimated_cost_usd": (left["estimated_cost_usd"] + right["estimated_cost_usd"]),
    }


def _sum_usage(items: list[UsagePayload]) -> UsagePayload:
    """Fold usage payloads in a deterministic order."""
    total = _zero_usage()
    for item in items:
        total = _add_usage(total, item)
    return total


def _feedback(blocking_issues: list[str]) -> str:
    """Format blocking issues for a synthesis revision."""
    return "\n".join(f"- {issue}" for issue in blocking_issues)


@workflow.defn
class StudyWorkflow:
    """Run the analyst fan-out and the synthesis/verification loop durably."""

    @workflow.run
    async def run(self, request: StudyWorkflowRequest) -> StudyWorkflowResult:
        """Execute one study and return its JSON-safe artefacts.

        Args:
            request: Serialised run configuration and frozen packs.

        Returns:
            Findings, the final definition, verification rounds, unresolved
            questions, per-stage usage and stage bounds.
        """
        config = request["config"]
        started_at = workflow.now()
        packs = sorted(request["packs"], key=lambda item: item["pack_id"])
        analyses: list[AnalysePackResult] = await asyncio.gather(
            *(
                workflow.execute_activity(
                    ANALYSE_PACK,
                    AnalysePackRequest(config=config, pack=pack),
                    start_to_close_timeout=ACTIVITY_TIMEOUT,
                    retry_policy=ACTIVITY_RETRY,
                )
                for pack in packs
            )
        )
        analyst_done = workflow.now()
        findings = [finding for analysis in analyses for finding in analysis["findings"]]
        analyst_usage = _sum_usage([analysis["usage"] for analysis in analyses])

        unresolved: AwaitConsultationsResult = await workflow.execute_activity(
            AWAIT_CONSULTATIONS,
            AwaitConsultationsRequest(
                config=config,
                deadline_seconds=request["consult_deadline_seconds"],
            ),
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )

        synthesis: SynthesiseResult = await workflow.execute_activity(
            SYNTHESISE,
            SynthesiseRequest(
                config=config,
                findings=findings,
                feedback=None,
                revision=0,
            ),
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )
        definition = synthesis["definition"]
        synthesis_usage = synthesis["usage"]
        synthesis_done = workflow.now()

        verification_rounds: list[dict[str, Any]] = []
        verification_usage = _zero_usage()
        for round_number in range(1, request["max_rounds"] + 1):
            verified: VerifyResult = await workflow.execute_activity(
                VERIFY,
                VerifyRequest(
                    config=config,
                    definition=definition,
                    findings=findings,
                    round_number=round_number,
                ),
                start_to_close_timeout=ACTIVITY_TIMEOUT,
                retry_policy=ACTIVITY_RETRY,
            )
            verification_rounds.append(verified["verification"])
            verification_usage = _add_usage(verification_usage, verified["usage"])
            blocking_issues: list[str] = verified["verification"].get("blocking_issues") or []
            if not blocking_issues or round_number == request["max_rounds"]:
                break
            synthesis = await workflow.execute_activity(
                SYNTHESISE,
                SynthesiseRequest(
                    config=config,
                    findings=findings,
                    feedback=_feedback(blocking_issues),
                    revision=round_number,
                ),
                start_to_close_timeout=ACTIVITY_TIMEOUT,
                retry_policy=ACTIVITY_RETRY,
            )
            definition = synthesis["definition"]
            synthesis_usage = _add_usage(synthesis_usage, synthesis["usage"])
        verification_done = workflow.now()

        return StudyWorkflowResult(
            findings=findings,
            definition=definition,
            verification_rounds=verification_rounds,
            unresolved=unresolved["unresolved"],
            usage={
                "analyst": analyst_usage,
                "synthesis": synthesis_usage,
                "verification": verification_usage,
            },
            bounds=StageBounds(
                analyst_started_at=started_at.isoformat(),
                analyst_finished_at=analyst_done.isoformat(),
                synthesis_started_at=analyst_done.isoformat(),
                synthesis_finished_at=synthesis_done.isoformat(),
                verification_started_at=synthesis_done.isoformat(),
                verification_finished_at=verification_done.isoformat(),
            ),
        )
