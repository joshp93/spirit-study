"""Run stages 2-4 through a durable Temporal workflow."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path

from temporalio.client import Client

from spirit_study.budget.ledger import BudgetLedger
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.result import StudyResult, Usage
from spirit_study.contracts.verification import Verification
from spirit_study.drivers.result_builder import StageWindow, build_result
from spirit_study.drivers.temporal_driver.activities import LLMFactory
from spirit_study.drivers.temporal_driver.messages import (
    STAGE_NAMES,
    RunConfig,
    StudyWorkflowRequest,
    StudyWorkflowResult,
    UsagePayload,
)
from spirit_study.drivers.temporal_driver.worker import (
    DEFAULT_SERVER_TARGET,
    DEFAULT_TASK_QUEUE,
    build_worker,
)
from spirit_study.drivers.temporal_driver.workflow import StudyWorkflow
from spirit_study.pipeline.prompts import DEFAULT_PROMPT_DIR
from spirit_study.pipeline.stages import StageOps

DRIVER_NAME = "temporal"
DEFAULT_MAX_ROUNDS = 2
ClientFactory = Callable[[], Awaitable[Client] | Client]


def _prompts_directory(ctx: DriverContext) -> Path:
    """Return the prompt template directory behind the context source."""
    directory = getattr(ctx.prompts, "directory", None)
    if isinstance(directory, (str, Path)):
        return Path(directory)
    return DEFAULT_PROMPT_DIR


def build_workflow_request(ctx: DriverContext, max_rounds: int) -> StudyWorkflowRequest:
    """Serialise a driver context into a workflow request.

    Args:
        ctx: The driver context for the run.
        max_rounds: Maximum synthesis/verification rounds.

    Returns:
        A JSON-safe workflow request.
    """
    return StudyWorkflowRequest(
        config=RunConfig(
            run_id=ctx.run_id,
            spec=ctx.spec.model_dump(mode="json"),
            prompts_dir=str(_prompts_directory(ctx)),
            blackboard_path=str(ctx.blackboard_path),
            run_dir=str(ctx.run_dir),
        ),
        pack_ids=sorted(pack.pack_id for pack in ctx.packs),
        max_rounds=max_rounds,
        consult_deadline_seconds=ctx.consult_deadline_seconds,
    )


def _context_llm_factory(ctx: DriverContext) -> LLMFactory:
    """Bind activities to the model client already held by the context."""
    return lambda: ctx.llm


def _parse_time(value: str) -> datetime:
    """Parse an ISO timestamp returned by the workflow clock."""
    return datetime.fromisoformat(value)


def _usage_ledger(usage: dict[str, UsagePayload]) -> BudgetLedger:
    """Rebuild a stage ledger from workflow-reported usage."""
    ledger = BudgetLedger()
    for stage in STAGE_NAMES:
        ledger.record(stage, Usage.model_validate(usage[stage]))
    return ledger


def _assemble_result(ctx: DriverContext, output: StudyWorkflowResult) -> StudyResult:
    """Assemble the shared study result from workflow output."""
    bounds = output["bounds"]
    ops = StageOps(
        ctx.run_id,
        ctx.spec,
        ctx.prompts,
        ctx.llm,
        ctx.blackboard,
        ledger=_usage_ledger(output["usage"]),
    )
    return build_result(
        ctx,
        DRIVER_NAME,
        ops,
        Definition.model_validate(output["definition"]),
        [Verification.model_validate(item) for item in output["verification_rounds"]],
        output["unresolved"],
        analyst=StageWindow(
            _parse_time(bounds["analyst_started_at"]),
            _parse_time(bounds["analyst_finished_at"]),
        ),
        synthesis=StageWindow(
            _parse_time(bounds["synthesis_started_at"]),
            _parse_time(bounds["synthesis_finished_at"]),
        ),
        verification=StageWindow(
            _parse_time(bounds["verification_started_at"]),
            _parse_time(bounds["verification_finished_at"]),
        ),
    )


async def _resolve_client(factory: ClientFactory) -> Client:
    """Resolve a client from a factory that may be sync or async."""
    client = factory()
    if inspect.isawaitable(client):
        return await client
    return client


async def _close_client(client: Client) -> None:
    """Close a client when the SDK exposes a close coroutine."""
    close = getattr(client, "close", None)
    if close is None:
        return
    result = close()
    if inspect.isawaitable(result):
        await result


class TemporalDriver:
    """Execute analysts, synthesis and verification as a Temporal workflow."""

    name = DRIVER_NAME

    def __init__(
        self,
        *,
        task_queue: str = DEFAULT_TASK_QUEUE,
        server_target: str = DEFAULT_SERVER_TARGET,
        client_factory: ClientFactory | None = None,
        llm_factory: LLMFactory | None = None,
        max_rounds: int = DEFAULT_MAX_ROUNDS,
        max_concurrent_activities: int | None = None,
        execution_timeout: timedelta | None = None,
    ):
        if max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")
        self.task_queue = task_queue
        self.server_target = server_target
        self.client_factory = client_factory
        self.llm_factory = llm_factory
        self.max_rounds = max_rounds
        self.max_concurrent_activities = max_concurrent_activities
        self.execution_timeout = execution_timeout

    async def _connect(self) -> Client:
        """Return an injected client or connect to the configured server."""
        if self.client_factory is not None:
            return await _resolve_client(self.client_factory)
        return await Client.connect(self.server_target)

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Run the workflow with an in-process worker and assemble the result.

        Args:
            ctx: The driver context for the run.

        Returns:
            The assembled study result.

        Raises:
            ValueError: If the run produces no verification round.
            Exception: Any workflow, activity or connection failure is
                propagated after the worker has been shut down.
        """
        client = await self._connect()
        owns_client = self.client_factory is None
        worker = build_worker(
            client,
            task_queue=self.task_queue,
            llm_factory=self.llm_factory or _context_llm_factory(ctx),
            max_concurrent_activities=self.max_concurrent_activities,
        )
        output: StudyWorkflowResult
        try:
            async with worker:
                handle = await client.start_workflow(
                    StudyWorkflow.run,
                    build_workflow_request(ctx, self.max_rounds),
                    id=f"study-{ctx.run_id}-{uuid.uuid4().hex[:8]}",
                    task_queue=self.task_queue,
                    execution_timeout=self.execution_timeout,
                )
                output = await handle.result()
        finally:
            if owns_client:
                await _close_client(client)
        return _assemble_result(ctx, output)
