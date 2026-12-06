"""Framework-agnostic stage operations shared by every driver."""

from __future__ import annotations

import json
from collections import Counter

from spirit_study.budget.ledger import BudgetLedger
from spirit_study.consult.service import wait_for_consultations
from spirit_study.contracts.analyst import AnalystInput, AnalystOutput
from spirit_study.contracts.blackboard import BlackboardProtocol
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMClient, LLMMessage, LLMRequest, LLMResponse
from spirit_study.contracts.prompts import PromptSource
from spirit_study.contracts.result import Usage
from spirit_study.contracts.run import Pack
from spirit_study.contracts.verification import Verification
from spirit_study.pipeline.parsing import (
    parse_analyst_output,
    parse_definition,
    parse_verification,
)

ANALYST_INSTRUCTIONS = (
    "Work only from this pack. Cite occurrences by their stable IDs. The editorial "
    "Strong's sense letter is a comparison point, never evidence."
)


class StageOps:
    """The three analysis stages, expressed as plain method calls."""

    def __init__(
        self,
        run_id: str,
        spec: LexemeSpec,
        prompts: PromptSource,
        llm: LLMClient,
        blackboard: BlackboardProtocol,
        ledger: BudgetLedger | None = None,
    ):
        self.run_id = run_id
        self.spec = spec
        self.prompts = prompts
        self.llm = llm
        self.blackboard = blackboard
        self.ledger = ledger or BudgetLedger()

    def usage_for(self, stage: str) -> Usage:
        """Return accumulated usage for one stage."""
        return self.ledger.usage_for(stage)

    @property
    def usage(self) -> Usage:
        """Return accumulated usage across all stages."""
        return self.ledger.usage

    def _call(
        self,
        task: str,
        prompt: str,
        metadata: dict[str, str],
    ) -> LLMResponse:
        """Send one structured request and accumulate its usage."""
        response = self.llm.complete(
            LLMRequest(
                task=task,  # type: ignore[arg-type]
                messages=[LLMMessage(role="user", content=prompt)],
                metadata=metadata,
            )
        )
        self.ledger.record(task, response.usage)
        return response

    def analyse(self, pack: Pack) -> list[Finding]:
        """Render the analyst prompt, call the model and write findings."""
        pack_json = json.dumps(pack.model_dump(mode="json"), sort_keys=True)
        prompt = self.prompts.render(
            "analyst",
            {
                "question": self.spec.question,
                "spec_json": self.spec.model_dump_json(indent=2),
                "pack_id": pack.pack_id,
                "pack_json": pack_json,
                "instructions": ANALYST_INSTRUCTIONS,
            },
        )
        analyst_input = AnalystInput(
            run_id=self.run_id,
            pack_id=pack.pack_id,
            spec=self.spec,
            passages=pack.passages,
            occurrences=pack.occurrences,
            instructions=ANALYST_INSTRUCTIONS,
            prompt=prompt.text,
            prompt_hash=prompt.content_hash,
        )
        metadata = {
            "run_id": self.run_id,
            "pack_id": pack.pack_id,
            "passage_ids": ",".join(item.passage_id for item in analyst_input.passages),
            "occurrence_ids": ",".join(item.occ_id for item in analyst_input.occurrences),
        }
        response = self._call("analyst", prompt.text, metadata)
        output: AnalystOutput = parse_analyst_output(response.text)
        for finding in output.findings:
            entry = self.blackboard.add(
                entry_id=f"finding:{finding.finding_id}",
                kind="finding",
                author_agent=finding.analyst,
                payload=finding.model_dump(mode="json"),
                model_profile=response.model_profile,
            )
            self.blackboard.resolve(entry.entry_id, {})
        for question in output.questions:
            self.blackboard.add(
                entry_id=f"question:{pack.pack_id}:{question.question_id}",
                kind="question",
                author_agent=f"analyst-{pack.pack_id}",
                payload=question.model_dump(mode="json"),
                model_profile=response.model_profile,
            )
        return list(output.findings)

    def wait_for_consultations(
        self,
        deadline_seconds: float,
        poll_seconds: float = 0.5,
    ) -> list[str]:
        """Wait for outstanding questions and return any that remain unresolved."""
        return wait_for_consultations(
            self.blackboard, deadline_seconds, poll_seconds
        )

    def synthesise(
        self,
        findings: list[Finding],
        feedback: str | None = None,
        revision: int = 0,
    ) -> Definition:
        """Render the synthesis prompt, call the model and write a definition.

        Args:
            findings: Findings gathered from every analyst.
            feedback: Optional blocking issues from a previous verification round.
            revision: Revision number; zero is the first synthesis.
        """
        findings_json = json.dumps(
            [finding.model_dump(mode="json") for finding in findings],
            sort_keys=True,
        )
        consultations = [
            entry.payload
            for entry in self.blackboard.entries(
                kind="consultation", status="resolved"
            )
        ]
        consultation_ids = [
            str(item.get("consultation_id"))
            for item in consultations
            if item.get("consultation_id")
        ]
        prompt = self.prompts.render(
            "synthesis",
            {
                "question": self.spec.question,
                "spec_json": self.spec.model_dump_json(indent=2),
                "findings_json": findings_json,
                "consultations_json": json.dumps(consultations, sort_keys=True),
            },
        )
        occurrence_ids = sorted(
            {
                evidence.ref
                for finding in findings
                for evidence in finding.evidence
                if evidence.kind == "occurrence"
            }
        )
        metadata = {
            "run_id": self.run_id,
            "finding_ids": ",".join(finding.finding_id for finding in findings),
            "occurrence_ids": ",".join(occurrence_ids[:3]),
            "consultation_ids": ",".join(consultation_ids),
        }
        prompt_text = prompt.text
        if feedback:
            prompt_text = (
                f"{prompt_text}\n\nPrevious verification blocking issues:\n{feedback}"
            )
        response = self._call("synthesis", prompt_text, metadata)
        definition = parse_definition(response.text)
        entry_id = f"definition:{definition.definition_id}"
        if revision:
            entry_id = f"{entry_id}:r{revision}"
        entry = self.blackboard.add(
            entry_id=entry_id,
            kind="decision",
            author_agent="synthesiser",
            payload=definition.model_dump(mode="json"),
            model_profile=response.model_profile,
        )
        self.blackboard.resolve(entry.entry_id, {})
        return definition

    def verify(
        self,
        definition: Definition,
        findings: list[Finding],
        round_number: int = 1,
    ) -> Verification:
        """Render the verification prompt, call the model and write a verdict."""
        prompt = self.prompts.render(
            "verification",
            {
                "definition_json": definition.model_dump_json(indent=2),
                "findings_json": json.dumps(
                    [finding.model_dump(mode="json") for finding in findings],
                    sort_keys=True,
                ),
                "round": str(round_number),
                "run_id": self.run_id,
            },
        )
        metadata = {
            "run_id": self.run_id,
            "definition_id": definition.definition_id,
            "finding_ids": ",".join(finding.finding_id for finding in findings),
            "round": str(round_number),
        }
        response = self._call("verification", prompt.text, metadata)
        verification = parse_verification(response.text)
        entry = self.blackboard.add(
            entry_id=f"verification:{round_number}:{definition.definition_id}",
            kind="decision",
            author_agent="verifier",
            payload=verification.model_dump(mode="json"),
            model_profile=response.model_profile,
        )
        self.blackboard.resolve(entry.entry_id, {})
        return verification

    def finding_counts(self) -> dict[str, int]:
        """Return blackboard entry counts by kind."""
        return Counter(entry.kind for entry in self.blackboard.entries())
