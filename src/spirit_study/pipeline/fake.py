"""A deterministic canned LLM for offline runs."""

from __future__ import annotations

import json

from spirit_study.contracts.analyst import AnalystOutput
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import EvidenceRef, Finding
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.result import Usage
from spirit_study.contracts.thesis import (
    Thesis,
    ThesisClaim,
    ThesisSection,
    ThesisSupport,
)
from spirit_study.contracts.verification import ClaimCheck, Verification


def _ids(value: str | None) -> list[str]:
    """Split a comma-separated metadata value."""
    if not value:
        return []
    return [part for part in value.split(",") if part]


def _analyst_output(metadata: dict[str, str]) -> AnalystOutput:
    """Build one deterministic finding for a pack."""
    pack_id = metadata.get("pack_id", "pack")
    passage_ids = _ids(metadata.get("passage_ids"))
    occurrence_ids = _ids(metadata.get("occurrence_ids"))
    evidence = [
        EvidenceRef(kind="occurrence", ref=occurrence_id) for occurrence_id in occurrence_ids[:3]
    ]
    if not evidence:
        evidence = [EvidenceRef(kind="aggregate", ref=f"pack:{pack_id}")]
    finding = Finding(
        finding_id=f"fake-{pack_id}-all",
        analyst=f"fake-analyst-{pack_id}",
        claim=(
            f"Pack {pack_id} contains {len(passage_ids)} passages and "
            f"{len(occurrence_ids)} focus occurrences; this is a structural "
            "observation from the frozen pack."
        ),
        evidence=evidence,
        confidence="high",
        method="hybrid",
        stats={
            "passages": float(len(passage_ids)),
            "occurrences": float(len(occurrence_ids)),
        },
        caveats=["Offline fixture: not a research conclusion."],
    )
    return AnalystOutput(findings=[finding], questions=[])


def _definition_output(metadata: dict[str, str]) -> Definition:
    """Build a deterministic definition from the available findings."""
    finding_ids = _ids(metadata.get("finding_ids"))
    occurrence_ids = _ids(metadata.get("occurrence_ids"))
    return Definition(
        definition_id="fake-definition",
        sense_label="emergent-usage",
        statement=(
            "In this offline fixture the focus lexeme is treated as one emergent usage "
            "cluster. This is a structural placeholder, not a research claim."
        ),
        scope="all",
        supporting_findings=finding_ids or ["fake-finding"],
        supporting_occurrences=occurrence_ids[:3] or ["fake-occurrence"],
        supporting_consultations=_ids(metadata.get("consultation_ids")),
        alternatives_considered=[
            "editorial G/H split",
            "corpus-specific distributions",
        ],
        confidence=0.5,
        source="induced",
    )


def _verification_output(metadata: dict[str, str]) -> Verification:
    """Build a deterministic verification round that accepts the fixture."""
    finding_ids = _ids(metadata.get("finding_ids"))
    definition_id = metadata.get("definition_id", "fake-definition")
    round_number = int(metadata.get("round", "1"))
    checks = [
        ClaimCheck(
            target_kind="finding",
            target_id=finding_id,
            verdict="supported",
            reason="Offline fixture: the finding cites a pack occurrence.",
        )
        for finding_id in finding_ids
    ]
    checks.append(
        ClaimCheck(
            target_kind="definition",
            target_id=definition_id,
            verdict="supported",
            reason="Offline fixture: every supporting ID exists on the blackboard.",
        )
    )
    return Verification(
        round=round_number,
        verifier_context_id=f"fake-fresh-{metadata.get('run_id', 'run')}",
        checks=checks,
        blocking_issues=[],
        summary="Offline fixture accepted; no blocking issues.",
    )


def _thesis_output(metadata: dict[str, str]) -> Thesis:
    """Build a deterministic, fully traceable thesis for offline tests."""
    finding_ids = _ids(metadata.get("finding_ids"))
    consultation_ids = _ids(metadata.get("consultation_ids"))
    definition_id = metadata.get("definition_id") or "fake-definition"
    panel_id = metadata.get("panel_id")
    support = [ThesisSupport(kind="finding", ref=finding_id) for finding_id in finding_ids[:2]]
    support.append(ThesisSupport(kind="definition", ref=definition_id))
    support.extend(
        ThesisSupport(kind="consultation", ref=consultation_id)
        for consultation_id in consultation_ids[:1]
    )
    if panel_id:
        support.append(ThesisSupport(kind="panel", ref=panel_id))
    raw_dissent = metadata.get("dissent")
    dissent: list[str] = []
    if raw_dissent:
        try:
            value = json.loads(raw_dissent)
        except json.JSONDecodeError:
            value = []
        if isinstance(value, list):
            dissent = [str(item) for item in value]
    return Thesis(
        thesis_id="fake-thesis",
        title="An offline fixture thesis",
        abstract=(
            "This is a structural placeholder. It demonstrates that every thesis "
            "claim can be traced to a recorded object."
        ),
        claims=[
            ThesisClaim(
                claim_id="c1",
                statement=(
                    "The validated definition is supported by the recorded "
                    "findings and by the verification chain."
                ),
                support=support,
            )
        ],
        sections=[
            ThesisSection(
                heading="Structural finding",
                body=(
                    "The offline fixture treats the definition as a placeholder "
                    "for a real research conclusion [c1]."
                ),
                claim_ids=["c1"],
            )
        ],
        limitations=["Offline fixture: not a research conclusion."],
        dissent=dissent,
    )


class FakeLLM:
    """A deterministic LLM stand-in. It never performs network calls."""

    model_profile = "fake"

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return a canned JSON response for the requested task."""
        if request.task == "analyst":
            text = _analyst_output(request.metadata).model_dump_json()
        elif request.task == "synthesis":
            text = _definition_output(request.metadata).model_dump_json()
        elif request.task == "writer":
            text = _thesis_output(request.metadata).model_dump_json()
        else:
            text = _verification_output(request.metadata).model_dump_json()
        prompt = "\n".join(message.content for message in request.messages)
        usage = Usage(
            calls=1,
            input_tokens=max(1, len(prompt) // 4),
            output_tokens=max(1, len(text) // 4),
            estimated_cost_usd=0.0,
        )
        return LLMResponse(text=text, usage=usage, model_profile=self.model_profile)


def parse_json(text: str) -> dict[str, object]:
    """Parse a JSON object, raising a clear error on malformed output."""
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"model did not return JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("model JSON must be an object")
    return value
