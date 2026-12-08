"""LangGraph orchestration for stages 2-4."""

from __future__ import annotations

import asyncio
from datetime import datetime

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.result import StudyResult, Usage
from spirit_study.drivers.langgraph_driver.graph import (
    build_checkpointer,
    build_study_graph,
)
from spirit_study.drivers.langgraph_driver.state import StudyState, initial_state
from spirit_study.drivers.result_builder import StageWindow, build_result
from spirit_study.pipeline.stages import StageOps

DEFAULT_MAX_ROUNDS = 2


class LangGraphDriver:
    """Run stages 2-4 as a checkpointed LangGraph state machine."""

    name = "langgraph"

    def __init__(
        self,
        max_rounds: int = DEFAULT_MAX_ROUNDS,
        checkpointer: BaseCheckpointSaver | None = None,
    ):
        if max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")
        self.max_rounds = max_rounds
        self._checkpointer = checkpointer or build_checkpointer()

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute the study graph and return its assembled result.

        Args:
            ctx: The shared driver context for the run.

        Returns:
            A validated study result.
        """
        ops = StageOps(
            ctx.run_id,
            ctx.spec,
            ctx.prompts,
            ctx.llm,
            ctx.blackboard,
            events=ctx.events,
        )
        graph = build_study_graph(ops, ctx, self.max_rounds, self._checkpointer)
        config = {"configurable": {"thread_id": thread_id(ctx)}}
        state = await asyncio.to_thread(self._invoke, graph, config)
        return assemble_result(ctx, self.name, state)

    def _invoke(
        self,
        graph: CompiledStateGraph,
        config: dict[str, object],
    ) -> StudyState:
        """Resume a checkpointed thread or start it from the initial state."""
        snapshot = graph.get_state(config)
        if snapshot.values:
            if snapshot.next:
                return graph.invoke(None, config)
            if snapshot.values.get("verifications"):
                return snapshot.values
        return graph.invoke(initial_state(), config)


def thread_id(ctx: DriverContext) -> str:
    """Return the stable checkpointer thread ID for a run."""
    return f"study:{ctx.run_id}"


def assemble_result(
    ctx: DriverContext,
    driver_name: str,
    state: StudyState,
) -> StudyResult:
    """Assemble a study result from the final graph state.

    Args:
        ctx: The shared driver context for the run.
        driver_name: Name recorded on the result.
        state: The completed graph state.

    Returns:
        A validated study result.

    Raises:
        RuntimeError: The graph finished without a definition or timings.
    """
    definition = state["definition"]
    if definition is None:
        raise RuntimeError("the study graph finished without a definition")
    ops = _seeded_ops(ctx, state)
    return build_result(
        ctx,
        driver_name,
        ops,
        definition,
        list(state["verifications"]),
        list(state["unresolved"]),
        analyst=StageWindow(
            _parse_time(state["analyst_started_at"]),
            _parse_time(state["analyst_finished_at"]),
        ),
        synthesis=StageWindow(
            _parse_time(state["synthesis_started_at"]),
            _parse_time(state["synthesis_finished_at"]),
        ),
        verification=StageWindow(
            _parse_time(state["verification_started_at"]),
            _parse_time(state["verification_finished_at"]),
        ),
    )


def _seeded_ops(ctx: DriverContext, state: StudyState) -> StageOps:
    """Rebuild stage operations with usage recorded in graph state."""
    ops = StageOps(
            ctx.run_id,
            ctx.spec,
            ctx.prompts,
            ctx.llm,
            ctx.blackboard,
            events=ctx.events,
        )
    for stage, usage in state["usage_by_stage"].items():
        ops.ledger.record(stage, Usage.model_validate(usage))
    return ops


def _parse_time(value: str | None) -> datetime:
    """Parse a required ISO 8601 timestamp from graph state."""
    if value is None:
        raise RuntimeError("the study graph finished without stage timestamps")
    return datetime.fromisoformat(value)
