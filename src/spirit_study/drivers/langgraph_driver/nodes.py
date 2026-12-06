"""Graph nodes for the LangGraph study driver."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime

from langgraph.types import Command, Send

from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.run import Pack
from spirit_study.contracts.verification import Verification
from spirit_study.drivers.langgraph_driver.state import AnalystBatch, StudyState
from spirit_study.pipeline.stages import StageOps

STAGES = ("analyst", "synthesis", "verification")


def now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat()


def ordered_findings(batches: list[AnalystBatch]) -> list[Finding]:
    """Flatten analyst batches in pack order.

    Args:
        batches: Findings grouped by the pack that produced them.

    Returns:
        Every finding, ordered by pack ID.
    """
    ordered = sorted(batches, key=lambda batch: batch[0])
    return [finding for _pack_id, batch in ordered for finding in batch]


def format_feedback(verification: Verification) -> str:
    """Format blocking issues for a synthesis revision.

    Args:
        verification: The verification round that reported the issues.

    Returns:
        One bullet per blocking issue.
    """
    return "\n".join(f"- {issue}" for issue in verification.blocking_issues)


def fan_out_node(_state: StudyState, packs: list[Pack]) -> Command:
    """Fan out one analysis task per pack in stable pack order.

    Args:
        packs: Frozen packs sorted by pack ID.

    Returns:
        A command that records the analyst start time and sends one task per pack.
    """
    update = {"analyst_started_at": now_iso()}
    if not packs:
        return Command(update=update, goto="synthesis")
    sends = [Send("analyse_pack", {"pack_id": pack.pack_id}) for pack in packs]
    return Command(update=update, goto=sends)


def analyse_pack(
    payload: Mapping[str, str],
    ops: StageOps,
    packs: Mapping[str, Pack],
) -> dict[str, list[AnalystBatch]]:
    """Analyse one pack and return its findings as a batch.

    Args:
        payload: The send payload holding the pack ID.
        ops: Shared stage operations.
        packs: Packs keyed by pack ID.

    Returns:
        A partial state update holding one batch.
    """
    pack_id = payload["pack_id"]
    return {"analyst_batches": [(pack_id, ops.analyse(packs[pack_id]))]}


def synthesise_first(
    state: StudyState,
    ops: StageOps,
    ctx: DriverContext,
) -> dict[str, object]:
    """Wait for consultations, then synthesise the first definition.

    Args:
        state: Current graph state.
        ops: Shared stage operations.
        ctx: The driver context holding the consultation deadline.

    Returns:
        A partial state update with findings, definition and timings.
    """
    findings = ordered_findings(state["analyst_batches"])
    started = now_iso()
    unresolved = ops.wait_for_consultations(ctx.consult_deadline_seconds)
    definition = ops.synthesise(findings)
    return {
        "findings": findings,
        "definition": definition,
        "unresolved": unresolved,
        "analyst_finished_at": started,
        "synthesis_started_at": started,
        "synthesis_finished_at": now_iso(),
    }


def verify(state: StudyState, ops: StageOps) -> dict[str, object]:
    """Run one verification round over the current definition.

    Args:
        state: Current graph state.
        ops: Shared stage operations.

    Returns:
        A partial state update holding the verification round.

    Raises:
        RuntimeError: The graph reached verification without a definition.
    """
    definition = state["definition"]
    if definition is None:
        raise RuntimeError("verification requires a definition")
    round_number = len(state["verifications"]) + 1
    started = state["verification_started_at"] or now_iso()
    verification = ops.verify(definition, state["findings"], round_number)
    return {
        "verifications": [verification],
        "verification_started_at": started,
    }


def route_after_verification(state: StudyState, max_rounds: int) -> str:
    """Continue to a revision while blocking issues and rounds remain.

    Args:
        state: Current graph state.
        max_rounds: The maximum number of verification rounds.

    Returns:
        The revise node or the finalize node.
    """
    verification = state["verifications"][-1]
    if verification.blocking_issues and len(state["verifications"]) < max_rounds:
        return "revise"
    return "finalize"


def revise(state: StudyState, ops: StageOps) -> dict[str, object]:
    """Synthesise a revision using the latest blocking issues.

    Args:
        state: Current graph state.
        ops: Shared stage operations.

    Returns:
        A partial state update holding the revised definition.
    """
    verification = state["verifications"][-1]
    definition = ops.synthesise(
        state["findings"],
        format_feedback(verification),
        verification.round,
    )
    return {"definition": definition}


def finalize(_state: StudyState, ops: StageOps) -> dict[str, object]:
    """Record stage usage and the verification finish time.

    Args:
        ops: Shared stage operations.

    Returns:
        A partial state update holding usage snapshots and the finish time.
    """
    return {
        "verification_finished_at": now_iso(),
        "usage_by_stage": {stage: ops.usage_for(stage).model_dump(mode="json") for stage in STAGES},
        "usage_total": ops.usage.model_dump(mode="json"),
    }
