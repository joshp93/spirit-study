"""The OpenHands driver: an external agent behind an MCP-only boundary."""

from __future__ import annotations

import asyncio
import inspect
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from spirit_study.budget.ledger import BudgetLedger
from spirit_study.config.paths import database_path
from spirit_study.contracts.blackboard import BlackboardProtocol
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.result import StudyResult
from spirit_study.drivers.openhands_driver.endpoint import McpEndpoint
from spirit_study.drivers.openhands_driver.runtime import (
    OpenHandsRuntime,
    RuntimeSession,
    SdkOpenHandsRuntime,
)
from spirit_study.drivers.result_builder import StageWindow, build_result
from spirit_study.mcp.server import McpService
from spirit_study.pipeline.stages import StageOps


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


@dataclass(frozen=True)
class _EntryHandle:
    """The minimal entry shape the analyst stage reads back."""

    entry_id: str


class _DiscardBlackboard:
    """Absorb the analyst pass without writing to the run's blackboard.

    The runtime computes findings locally before posting them through MCP.
    This board keeps that computation from persisting anything on the host.
    """

    def add(
        self,
        entry_id: str,
        kind: str,
        author_agent: str,
        payload: dict[str, Any],
        *,
        parent_id: str | None = None,
        model_profile: str | None = None,
    ) -> _EntryHandle:
        """Discard one entry and return its identifier."""
        return _EntryHandle(entry_id)

    def resolve(self, entry_id: str, payload: dict[str, Any]) -> _EntryHandle:
        """Discard one resolution and return the entry identifier."""
        return _EntryHandle(entry_id)


def _collect_findings(blackboard: BlackboardProtocol) -> list[Finding]:
    """Return every finding the runtime wrote, ordered by finding ID."""
    findings = [
        Finding.model_validate(entry.payload)
        for entry in blackboard.entries(kind="finding")
    ]
    return sorted(findings, key=lambda finding: finding.finding_id)


class OpenHandsDriver:
    """Run stages 2-4 through an agent that only sees MCP.

    The driver starts an MCP endpoint over the run's corpus and blackboard,
    hands its URL to an injectable runtime, then reads the findings the
    runtime posted and assembles the study result through the shared stages.
    """

    name = "openhands"

    def __init__(
        self,
        runtime: OpenHandsRuntime | None = None,
        *,
        corpus_path: Path | None = None,
        mcp_host: str | None = None,
        mcp_port: int = 0,
        mcp_public_host: str | None = None,
        mcp_url: str | None = None,
        max_rounds: int = 2,
        consult_poll_seconds: float = 0.5,
    ):
        if mcp_port < 0:
            raise ValueError("mcp_port must be zero (ephemeral) or positive")
        if max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")
        live = runtime is None
        self.runtime = runtime or SdkOpenHandsRuntime()
        self.corpus_path = Path(corpus_path) if corpus_path is not None else database_path()
        self.mcp_host = mcp_host or ("0.0.0.0" if live else "127.0.0.1")
        self.mcp_port = mcp_port
        self.mcp_public_host = (
            mcp_public_host
            if mcp_public_host is not None
            else ("host.docker.internal" if live else None)
        )
        self.mcp_url = mcp_url
        self.max_rounds = max_rounds
        self.consult_poll_seconds = consult_poll_seconds

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Invoke the runtime, collect its findings, then synthesise and verify."""
        ledger = BudgetLedger()
        analysis_ops = StageOps(
            ctx.run_id,
            ctx.spec,
            ctx.prompts,
            ctx.llm,
            _DiscardBlackboard(),
            ledger,
            events=ctx.events,
        )
        ops = StageOps(
            ctx.run_id,
            ctx.spec,
            ctx.prompts,
            ctx.llm,
            ctx.blackboard,
            ledger,
            events=ctx.events,
        )
        started = _now()

        with self._endpoint(ctx) as mcp_url:
            session = RuntimeSession(
                run_id=ctx.run_id,
                mcp_url=mcp_url,
                packs=sorted(ctx.packs, key=lambda item: item.pack_id),
                analysis_ops=analysis_ops,
            )
            await self._invoke(session)
        analyst_done = _now()

        findings = _collect_findings(ctx.blackboard)
        unresolved = await asyncio.to_thread(
            ops.wait_for_consultations,
            ctx.consult_deadline_seconds,
            self.consult_poll_seconds,
        )
        definition = await asyncio.to_thread(ops.synthesise, findings)
        synthesis_done = _now()
        verification_rounds = []
        for round_number in range(1, self.max_rounds + 1):
            verification = await asyncio.to_thread(
                ops.verify, definition, findings, round_number
            )
            verification_rounds.append(verification)
            if not verification.blocking_issues:
                break
            if round_number == self.max_rounds:
                break
            feedback = "\n".join(
                f"- {issue}" for issue in verification.blocking_issues
            )
            definition = await asyncio.to_thread(
                ops.synthesise, findings, feedback, round_number
            )
        verification_done = _now()

        return build_result(
            ctx,
            self.name,
            ops,
            definition,
            verification_rounds,
            unresolved,
            analyst=StageWindow(started, analyst_done),
            synthesis=StageWindow(analyst_done, synthesis_done),
            verification=StageWindow(synthesis_done, verification_done),
        )

    def _endpoint(self, ctx: DriverContext) -> AbstractContextManager[str]:
        """Return a context manager yielding the run's MCP URL."""
        if self.mcp_url is not None:
            return nullcontext(self.mcp_url)
        service = McpService(self.corpus_path, ctx.blackboard)
        return McpEndpoint(
            service,
            self.mcp_host,
            self.mcp_port,
            self.mcp_public_host,
        )

    async def _invoke(self, session: RuntimeSession) -> None:
        """Call the runtime, offloading it when it is synchronous."""
        if inspect.iscoroutinefunction(self.runtime.run):
            await self.runtime.run(session)
        else:
            await asyncio.to_thread(self.runtime.run, session)
