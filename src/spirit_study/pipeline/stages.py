"""Framework-agnostic stage operations shared by every driver."""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from collections.abc import Callable

from spirit_study.budget.ledger import BudgetLedger
from spirit_study.consult.service import wait_for_consultations
from spirit_study.contracts.analyst import AnalystInput, AnalystOutput
from spirit_study.contracts.blackboard import BlackboardProtocol
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.events import EventSink
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import (
    LLMClient,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    StreamingUnsupportedError,
)
from spirit_study.contracts.prompts import PromptSource
from spirit_study.contracts.result import Usage
from spirit_study.contracts.run import Pack
from spirit_study.contracts.verification import ClaimCheck, Verification
from spirit_study.pipeline.pack_prompt import pack_json
from spirit_study.pipeline.parsing import (
    parse_analyst_output,
    parse_definition,
    parse_verification,
)

ANALYST_INSTRUCTIONS = (
    "Work only from this pack. Cite occurrences by their stable IDs. The editorial "
    "Strong's sense letter is a comparison point, never evidence."
)


def _id_key(value: str) -> str:
    """Return a case- and punctuation-insensitive key for an ID."""
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _resolve_finding_id(
    candidate: str,
    valid: set[str],
    normalised: dict[str, str],
) -> str | None:
    """Resolve a finding ID, tolerating case and punctuation differences."""
    if candidate in valid:
        return candidate
    return normalised.get(_id_key(candidate))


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
        events: EventSink | None = None,
    ):
        self.run_id = run_id
        self.spec = spec
        self.prompts = prompts
        self.llm = llm
        self.blackboard = blackboard
        self.ledger = ledger or BudgetLedger()
        self.events = events

    def _emit(self, kind: str, **data: object) -> None:
        """Report one progress event when a sink is configured."""
        if self.events is not None:
            self.events.emit(kind, **data)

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
        """Send one structured request, stream when possible and record usage."""
        request = LLMRequest(
            task=task,  # type: ignore[arg-type]
            messages=[LLMMessage(role="user", content=prompt)],
            metadata=metadata,
        )
        label = (
            metadata.get("pack_id")
            or metadata.get("definition_id")
            or metadata.get("round", "")
        )
        self._emit("call_start", task=task, label=label, metadata=metadata)
        started = time.monotonic()
        streamed = False
        on_delta, flush = self._delta_sink(task, label)
        try:
            stream_method = getattr(self.llm, "stream_complete", None)
            if self.events is not None and callable(stream_method):
                try:
                    response = stream_method(request, on_delta=on_delta)
                    streamed = True
                except StreamingUnsupportedError:
                    response = self.llm.complete(request)
            else:
                response = self.llm.complete(request)
        finally:
            flush()
        self.ledger.record(task, response.usage)
        self._emit(
            "call_end",
            task=task,
            label=label,
            model_profile=response.model_profile,
            usage=response.usage.model_dump(mode="json"),
            seconds=round(time.monotonic() - started, 1),
            streamed=streamed,
            text=None if streamed else response.text,
        )
        return response

    def _delta_sink(
        self, task: str, label: str
    ) -> tuple[Callable[..., None], Callable[[], None]]:
        """Return a throttled delta callback and a flush function."""
        buffer: list[tuple[str, str]] = []
        last = [time.monotonic()]

        def flush() -> None:
            for channel, text in buffer:
                self._emit(
                    "delta", task=task, label=label, channel=channel, text=text
                )
            buffer.clear()
            last[0] = time.monotonic()

        def on_delta(text: str, channel: str = "content") -> None:
            if not text:
                return
            buffer.append((channel, text))
            if time.monotonic() - last[0] >= 0.25:
                flush()

        return on_delta, flush

    def _parse_with_repair[OutputT](
        self,
        task: str,
        prompt_text: str,
        metadata: dict[str, str],
        parser: Callable[[str], OutputT],
    ) -> tuple[OutputT, LLMResponse]:
        """Parse a reply, retrying once with the validation error.

        Args:
            task: Stage name recorded on the usage ledger.
            prompt_text: The rendered stage prompt.
            metadata: Structured metadata passed to the model client.
            parser: Contract parser for the expected reply.

        Returns:
            The parsed output and the response that produced it.

        Raises:
            ValueError: Both the first reply and the repair reply failed to parse.
        """
        response = self._call(task, prompt_text, metadata)
        try:
            return parser(response.text), response
        except ValueError as exc:
            repair_prompt = (
                "Your previous reply failed validation:\n"
                f"{exc}\n\nPrevious reply:\n{response.text}\n\n"
                "Return only a corrected JSON object for the same task."
            )
            retry = self._call(task, repair_prompt, metadata)
            try:
                return parser(retry.text), retry
            except ValueError:
                raise exc from None

    def analyse(self, pack: Pack) -> list[Finding]:
        """Render the analyst prompt, call the model and write findings."""
        self._emit("pack_start", pack_id=pack.pack_id)
        pack_payload = pack_json(pack)
        prompt = self.prompts.render(
            "analyst",
            {
                "question": self.spec.question,
                "spec_json": self.spec.model_dump_json(indent=2),
                "pack_id": pack.pack_id,
                "pack_json": pack_payload,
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
        valid_occurrence_refs = {
            occurrence.occ_id for occurrence in pack.occurrences
        }

        def parse_with_evidence(text: str) -> AnalystOutput:
            """Parse analyst output and require occurrence refs to resolve."""
            output = parse_analyst_output(text)
            unknown = sorted(
                {
                    evidence.ref
                    for finding in output.findings
                    for evidence in finding.evidence
                    if evidence.kind == "occurrence"
                    and evidence.ref not in valid_occurrence_refs
                }
            )
            if unknown:
                raise ValueError(
                    "Unknown occurrence evidence refs: "
                    + ", ".join(unknown)
                    + ". Use only these occurrence IDs from the pack: "
                    + ", ".join(sorted(valid_occurrence_refs))
                )
            return output

        output, response = self._parse_with_repair(
            "analyst", prompt.text, metadata, parse_with_evidence
        )
        for finding in output.findings:
            entry = self.blackboard.add(
                entry_id=f"finding:{finding.finding_id}",
                kind="finding",
                author_agent=finding.analyst,
                payload=finding.model_dump(mode="json"),
                model_profile=response.model_profile,
            )
            self.blackboard.resolve(entry.entry_id, {})
            self._emit(
                "finding",
                finding_id=finding.finding_id,
                analyst=finding.analyst,
                confidence=finding.confidence,
                claim=finding.claim,
            )
        for question in output.questions:
            self.blackboard.add(
                entry_id=f"question:{pack.pack_id}:{question.question_id}",
                kind="question",
                author_agent=f"analyst-{pack.pack_id}",
                payload=question.model_dump(mode="json"),
                model_profile=response.model_profile,
            )
            self._emit(
                "question",
                question_id=question.question_id,
                complexity=question.complexity,
                why=question.why_it_matters,
            )
        return list(output.findings)

    def wait_for_consultations(
        self,
        deadline_seconds: float,
        poll_seconds: float = 0.5,
    ) -> list[str]:
        """Wait for outstanding questions and return any that remain unresolved."""
        pending = [
            entry.entry_id
            for entry in self.blackboard.entries(kind="question")
            if entry.status in {"open", "investigating"}
        ]
        self._emit(
            "consultation_wait",
            pending=len(pending),
            deadline=deadline_seconds,
        )
        unresolved = wait_for_consultations(
            self.blackboard, deadline_seconds, poll_seconds
        )
        self._emit("consultation_result", unresolved=len(unresolved))
        return unresolved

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
        finding_ids = sorted({finding.finding_id for finding in findings})
        metadata = {
            "run_id": self.run_id,
            "finding_ids": ",".join(finding_ids),
            "occurrence_ids": ",".join(occurrence_ids[:3]),
            "consultation_ids": ",".join(consultation_ids),
        }
        prompt_text = (
            prompt.text
            + "\n\nUse only these finding IDs, copied exactly. Do not invent IDs "
            "or change prefixes:\n"
            + "\n".join(finding_ids)
        )
        if feedback:
            prompt_text = (
                f"{prompt_text}\n\nPrevious verification blocking issues:\n{feedback}"
            )

        valid_ids = set(finding_ids)
        normalised_ids = {_id_key(value): value for value in finding_ids}
        valid_occurrence_ids = {
            evidence.ref
            for finding in findings
            for evidence in finding.evidence
            if evidence.kind == "occurrence"
        }

        def parse_with_citations(text: str) -> Definition:
            """Parse a definition and resolve every citation."""
            definition = parse_definition(text)
            resolved: list[str] = []
            unknown: list[str] = []
            for candidate in definition.supporting_findings:
                real = _resolve_finding_id(
                    candidate, valid_ids, normalised_ids
                )
                if real is None:
                    unknown.append(candidate)
                else:
                    resolved.append(real)
            if unknown:
                raise ValueError(
                    "Unknown supporting_findings: "
                    + ", ".join(sorted(set(unknown)))
                    + ". Use only these finding IDs exactly: "
                    + ", ".join(finding_ids)
                )
            unknown_occurrences = sorted(
                set(definition.supporting_occurrences)
                - valid_occurrence_ids
            )
            if unknown_occurrences:
                raise ValueError(
                    "Unknown supporting_occurrences: "
                    + ", ".join(unknown_occurrences)
                    + ". Use only occurrence IDs cited by the findings: "
                    + ", ".join(sorted(valid_occurrence_ids))
                )
            return definition.model_copy(
                update={
                    "supporting_findings": list(dict.fromkeys(resolved))
                }
            )

        definition, response = self._parse_with_repair(
            "synthesis", prompt_text, metadata, parse_with_citations
        )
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
        self._emit(
            "definition",
            definition_id=definition.definition_id,
            confidence=definition.confidence,
            findings=len(definition.supporting_findings),
            occurrences=len(definition.supporting_occurrences),
        )
        return definition

    def verify(
        self,
        definition: Definition,
        findings: list[Finding],
        round_number: int = 1,
    ) -> Verification:
        """Render the verification prompt, call the model and write a verdict."""
        cited_ids = set(definition.supporting_findings)
        cited_findings = [
            finding for finding in findings if finding.finding_id in cited_ids
        ]
        prompt = self.prompts.render(
            "verification",
            {
                "definition_json": definition.model_dump_json(indent=2),
                "findings_json": json.dumps(
                    [
                        finding.model_dump(mode="json")
                        for finding in cited_findings
                    ],
                    sort_keys=True,
                ),
                "round": str(round_number),
                "run_id": self.run_id,
            },
        )
        finding_ids = sorted(
            {finding.finding_id for finding in cited_findings}
        )
        metadata = {
            "run_id": self.run_id,
            "definition_id": definition.definition_id,
            "finding_ids": ",".join(finding_ids),
            "round": str(round_number),
        }
        prompt_text = (
            prompt.text
            + f"\n\nThe candidate definition ID is {definition.definition_id}.\n"
            + "Use only these finding IDs, copied exactly:\n"
            + "\n".join(finding_ids)
            + "\n\nCheck only the definition and the findings it cites in "
            "supporting_findings. Emit one check for the definition and one "
            "per cited finding. Do not emit checks for findings the definition "
            "does not cite."
        )

        valid_ids = set(finding_ids)
        normalised_ids = {_id_key(value): value for value in finding_ids}

        def parse_with_targets(text: str) -> Verification:
            """Parse a verification and resolve every target."""
            verification = parse_verification(text)
            checks: list[ClaimCheck] = []
            problems: list[str] = []
            for check in verification.checks:
                if check.target_kind == "definition":
                    if check.target_id != definition.definition_id:
                        problems.append(
                            f"definition target {check.target_id!r} must equal "
                            f"{definition.definition_id!r}"
                        )
                    checks.append(check)
                    continue
                real = _resolve_finding_id(
                    check.target_id, valid_ids, normalised_ids
                )
                if real is None:
                    problems.append(
                        f"unknown finding target {check.target_id!r}"
                    )
                    checks.append(check)
                else:
                    checks.append(
                        check.model_copy(update={"target_id": real})
                    )
            if problems:
                raise ValueError(
                    "; ".join(problems)
                    + ". Use only the definition ID above and these finding "
                    "IDs: "
                    + ", ".join(finding_ids)
                )
            return verification.model_copy(update={"checks": checks})

        verification, response = self._parse_with_repair(
            "verification", prompt_text, metadata, parse_with_targets
        )
        entry = self.blackboard.add(
            entry_id=f"verification:{round_number}:{definition.definition_id}",
            kind="decision",
            author_agent="verifier",
            payload=verification.model_dump(mode="json"),
            model_profile=response.model_profile,
        )
        self.blackboard.resolve(entry.entry_id, {})
        self._emit(
            "verification",
            round=verification.round,
            blocking=len(verification.blocking_issues),
            checks=len(verification.checks),
        )
        return verification

    def finding_counts(self) -> dict[str, int]:
        """Return blackboard entry counts by kind."""
        return Counter(entry.kind for entry in self.blackboard.entries())
