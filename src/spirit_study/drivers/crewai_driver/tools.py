"""CrewAI tools that expose the shared stage operations to agents."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from crewai.tools import BaseTool
from pydantic import BaseModel

from spirit_study.contracts.run import Pack
from spirit_study.drivers.crewai_driver.session import StudySession


class NoArguments(BaseModel):
    """An empty argument schema for stage tools that take no input."""


class AnalysePackTool(BaseTool):
    """Run the analyst stage for one frozen pack."""

    name: str = "analyse_pack"
    description: str = "Analyse one frozen pack and return its structured findings."
    args_schema: type[BaseModel] = NoArguments
    session: StudySession
    pack: Pack

    def _run(self) -> str:
        """Analyse the bound pack and record its findings.

        Returns:
            The findings encoded as a JSON array.
        """
        findings = self.session.ops.analyse(self.pack)
        self.session.record_findings(self.pack.pack_id, findings)
        return json.dumps(
            [finding.model_dump(mode="json") for finding in findings],
            sort_keys=True,
        )


class WaitForConsultationsTool(BaseTool):
    """Collect unresolved analyst questions after analysis completes."""

    name: str = "wait_for_consultations"
    description: str = "Wait for open analyst questions and record any that remain unresolved."
    args_schema: type[BaseModel] = NoArguments
    session: StudySession
    deadline_seconds: float = 0.0

    def _run(self) -> str:
        """Wait for consultations and record the unresolved question IDs.

        Returns:
            The unresolved question IDs encoded as a JSON array.
        """
        self.session.unresolved = self.session.ops.wait_for_consultations(self.deadline_seconds)
        return json.dumps(self.session.unresolved)


class SynthesiseTool(BaseTool):
    """Synthesise one definition from every recorded finding."""

    name: str = "synthesise_definition"
    description: str = "Synthesise one definition from every recorded finding."
    args_schema: type[BaseModel] = NoArguments
    session: StudySession
    feedback: str | None = None
    revision: int = 0

    def _run(self) -> str:
        """Synthesise a definition and record it on the session.

        Returns:
            The definition encoded as JSON.
        """
        definition = self.session.ops.synthesise(
            self.session.findings(), self.feedback, self.revision
        )
        self.session.definition = definition
        if self.session.synthesis_finished_at is None:
            self.session.synthesis_finished_at = datetime.now(UTC)
        return definition.model_dump_json()


class VerifyDefinitionTool(BaseTool):
    """Verify the latest definition against the recorded findings."""

    name: str = "verify_definition"
    description: str = "Verify the latest definition against the recorded findings."
    args_schema: type[BaseModel] = NoArguments
    session: StudySession
    round_number: int = 1

    def _run(self) -> str:
        """Verify the current definition and record the verdict.

        Returns:
            The verification encoded as JSON.

        Raises:
            ValueError: No definition has been synthesised yet.
        """
        if self.session.definition is None:
            raise ValueError("verification requires a synthesised definition")
        verification = self.session.ops.verify(
            self.session.definition, self.session.findings(), self.round_number
        )
        self.session.verification = verification
        self.session.verification_finished_at = datetime.now(UTC)
        return verification.model_dump_json()
