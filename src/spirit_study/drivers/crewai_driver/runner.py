"""Run stages 2-4 with CrewAI agents, tasks and crews."""

from __future__ import annotations

import os
from datetime import UTC, datetime

from crewai import Agent, Crew, Process, Task
from crewai.tools import BaseTool

from spirit_study.contracts.definition import Definition
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.result import StudyResult
from spirit_study.contracts.run import Pack
from spirit_study.contracts.verification import Verification
from spirit_study.drivers.crewai_driver.llm import DeterministicCrewLLM
from spirit_study.drivers.crewai_driver.session import StudySession
from spirit_study.drivers.crewai_driver.tools import (
    AnalysePackTool,
    SynthesiseTool,
    VerifyDefinitionTool,
    WaitForConsultationsTool,
)
from spirit_study.drivers.result_builder import StageWindow, build_result
from spirit_study.pipeline.stages import StageOps

DEFAULT_MAX_ROUNDS = 2
ANALYST_GOAL = "Analyse the assigned pack and report evidence-backed findings."
ANALYST_BACKSTORY = "A careful analyst who works only from frozen packs and cites stable IDs."
COORDINATOR_GOAL = "Collect analyst questions and record any that stay unresolved."
COORDINATOR_BACKSTORY = "A coordinator that gathers analyst output before synthesis begins."
SYNTHESISER_GOAL = "Synthesise one definition from every recorded finding."
SYNTHESISER_BACKSTORY = "A synthesiser that reconciles findings into a single induced definition."
VERIFIER_GOAL = "Verify the definition against the recorded findings."
VERIFIER_BACKSTORY = "A verifier that checks every claim against the findings and packs."


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


def _feedback(verification: Verification) -> str:
    """Format blocking issues for a synthesis revision.

    Args:
        verification: The verification round that raised the issues.

    Returns:
        One bullet per blocking issue.
    """
    return "\n".join(f"- {issue}" for issue in verification.blocking_issues)


def _configure_offline_crewai() -> None:
    """Disable CrewAI telemetry before crews are built."""
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")


def _build_agent(
    role: str,
    goal: str,
    backstory: str,
    tool: BaseTool,
) -> Agent:
    """Build one deterministic tool-dispatching CrewAI agent.

    Args:
        role: The agent's role name.
        goal: The agent's goal.
        backstory: The agent's backstory.
        tool: The single stage tool the agent may invoke.

    Returns:
        A CrewAI agent wired to the deterministic adapter.
    """
    return Agent(
        role=role,
        goal=goal,
        backstory=backstory,
        llm=DeterministicCrewLLM(model="deterministic"),
        tools=[tool],
        allow_delegation=False,
        cache=False,
        respect_context_window=False,
        verbose=False,
        max_iter=2,
    )


def _analysis_crew(
    session: StudySession,
    packs: list[Pack],
    deadline_seconds: float,
) -> Crew:
    """Build the analysis crew: one async task per pack plus a coordinator.

    Args:
        session: Shared stage state and tool backend.
        packs: Packs to analyse in ascending ID order.
        deadline_seconds: Consultation deadline passed to the coordinator tool.

    Returns:
        A sequential crew whose analysis tasks run asynchronously.
    """
    agents: list[Agent] = []
    tasks: list[Task] = []
    for pack in packs:
        tool = AnalysePackTool(session=session, pack=pack)
        analyst = _build_agent(f"Analyst {pack.pack_id}", ANALYST_GOAL, ANALYST_BACKSTORY, tool)
        agents.append(analyst)
        tasks.append(
            Task(
                description=f"Analyse pack {pack.pack_id} with the analyse_pack tool.",
                expected_output="Structured findings for the pack.",
                agent=analyst,
                async_execution=True,
            )
        )
    coordinator = _build_agent(
        "Analysis Coordinator",
        COORDINATOR_GOAL,
        COORDINATOR_BACKSTORY,
        WaitForConsultationsTool(session=session, deadline_seconds=deadline_seconds),
    )
    agents.append(coordinator)
    tasks.append(
        Task(
            description="Wait for consultations and record any unresolved question IDs.",
            expected_output="Unresolved question IDs.",
            agent=coordinator,
        )
    )
    return Crew(
        agents=agents,
        tasks=tasks,
        process=Process.sequential,
        cache=False,
        verbose=False,
        tracing=False,
    )


def _synthesis_crew(
    session: StudySession,
    feedback: str | None,
    revision: int,
    round_number: int,
) -> Crew:
    """Build one synthesis and verification crew.

    Args:
        session: Shared stage state and tool backend.
        feedback: Blocking issues from the previous round, if any.
        revision: Synthesis revision number; zero is the first synthesis.
        round_number: Verification round number.

    Returns:
        A sequential crew that synthesises and then verifies.
    """
    synthesiser = _build_agent(
        "Synthesiser",
        SYNTHESISER_GOAL,
        SYNTHESISER_BACKSTORY,
        SynthesiseTool(session=session, feedback=feedback, revision=revision),
    )
    verifier = _build_agent(
        "Verifier",
        VERIFIER_GOAL,
        VERIFIER_BACKSTORY,
        VerifyDefinitionTool(session=session, round_number=round_number),
    )
    tasks = [
        Task(
            description=(
                "Synthesise one definition from every recorded finding "
                "with the synthesise_definition tool."
            ),
            expected_output="One definition.",
            agent=synthesiser,
        ),
        Task(
            description="Verify the latest definition with the verify_definition tool.",
            expected_output="One verification verdict.",
            agent=verifier,
        ),
    ]
    return Crew(
        agents=[synthesiser, verifier],
        tasks=tasks,
        process=Process.sequential,
        cache=False,
        verbose=False,
        tracing=False,
    )


class CrewAIDriver:
    """Orchestrate stages 2-4 with CrewAI agents, tasks and crews.

    CrewAI owns role, task and crew scheduling and invokes the stage tools.
    Every tool delegates to :class:`StageOps`, so all model usage is recorded
    on the run's LLM client and no agent makes an unaccounted provider call.
    """

    name = "crewai"

    def __init__(self, max_rounds: int = DEFAULT_MAX_ROUNDS):
        """Configure the driver.

        Args:
            max_rounds: Maximum verification rounds before stopping.

        Raises:
            ValueError: ``max_rounds`` is below one.
        """
        if max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")
        self.max_rounds = max_rounds

    async def run(self, ctx: DriverContext) -> StudyResult:
        """Execute analysis, synthesis and verification as CrewAI crews.

        Args:
            ctx: The driver context for the run.

        Returns:
            The assembled study result.
        """
        _configure_offline_crewai()
        ops = StageOps(
            ctx.run_id,
            ctx.spec,
            ctx.prompts,
            ctx.llm,
            ctx.blackboard,
            events=ctx.events,
        )
        session = StudySession(ops=ops)
        started = _now()

        await self._analyse(ctx, session)
        analyst_done = _now()

        await self._synthesise_and_verify(session, None, 0, 1)
        rounds = [self._require_verification(session)]
        synthesis_done = self._require_synthesis_time(session)

        for round_number in range(2, self.max_rounds + 1):
            if not rounds[-1].blocking_issues:
                break
            await self._synthesise_and_verify(
                session,
                _feedback(rounds[-1]),
                round_number - 1,
                round_number,
            )
            rounds.append(self._require_verification(session))
        verification_done = _now()

        return build_result(
            ctx,
            self.name,
            ops,
            self._require_definition(session),
            rounds,
            session.unresolved,
            analyst=StageWindow(started, analyst_done),
            synthesis=StageWindow(analyst_done, synthesis_done),
            verification=StageWindow(synthesis_done, verification_done),
        )

    async def _analyse(self, ctx: DriverContext, session: StudySession) -> None:
        """Run every pack's analysis task and the consultation coordinator.

        Args:
            ctx: The driver context for the run.
            session: Shared stage state and tool backend.
        """
        packs = sorted(ctx.packs, key=lambda pack: pack.pack_id)
        crew = _analysis_crew(session, packs, ctx.consult_deadline_seconds)
        await crew.kickoff_async()

    async def _synthesise_and_verify(
        self,
        session: StudySession,
        feedback: str | None,
        revision: int,
        round_number: int,
    ) -> None:
        """Run one synthesis and verification crew.

        Args:
            session: Shared stage state and tool backend.
            feedback: Blocking issues from the previous round, if any.
            revision: Synthesis revision number.
            round_number: Verification round number.
        """
        crew = _synthesis_crew(session, feedback, revision, round_number)
        await crew.kickoff_async()

    @staticmethod
    def _require_definition(session: StudySession) -> Definition:
        """Return the synthesised definition or fail clearly.

        Args:
            session: Shared stage state.

        Returns:
            The synthesised definition.

        Raises:
            RuntimeError: The synthesis tool did not record a definition.
        """
        if session.definition is None:
            raise RuntimeError("the synthesis task produced no definition")
        return session.definition

    @staticmethod
    def _require_synthesis_time(session: StudySession) -> datetime:
        """Return the first synthesis completion time or fail clearly.

        Args:
            session: Shared stage state.

        Returns:
            The first synthesis completion time.

        Raises:
            RuntimeError: The synthesis tool did not record a completion time.
        """
        if session.synthesis_finished_at is None:
            raise RuntimeError("the synthesis task recorded no completion time")
        return session.synthesis_finished_at

    @staticmethod
    def _require_verification(session: StudySession) -> Verification:
        """Return the latest verification verdict or fail clearly.

        Args:
            session: Shared stage state.

        Returns:
            The latest verification verdict.

        Raises:
            RuntimeError: The verification tool did not record a verdict.
        """
        if session.verification is None:
            raise RuntimeError("the verification task produced no verdict")
        return session.verification
