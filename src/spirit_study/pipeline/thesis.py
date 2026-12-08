"""Generate and render the auditable thesis document."""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.config.paths import project_root
from spirit_study.contracts.consultation import Consultation
from spirit_study.contracts.events import EventSink
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.llm import (
    LLMClient,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    StreamingUnsupportedError,
)
from spirit_study.contracts.panel import PanelReview
from spirit_study.contracts.result import StudyResult, Usage
from spirit_study.contracts.run import RunManifest
from spirit_study.contracts.thesis import Thesis, ThesisRecord
from spirit_study.pipeline.assemble import load_result
from spirit_study.pipeline.panel import load_panel
from spirit_study.pipeline.parsing import parse_model
from spirit_study.pipeline.prompts import PromptRegistry


@dataclass(frozen=True)
class ThesisContext:
    """The recorded material a thesis may draw on."""

    result: StudyResult
    findings: list[Finding]
    consultations: list[Consultation]
    panel: PanelReview | None
    allowed: dict[str, list[str]]
    dissent: list[str]


def _allowed_refs(result: StudyResult, panel: PanelReview | None) -> dict[str, list[str]]:
    """Return every reference a thesis claim may cite."""
    rounds = [f"round:{item.round}" for item in result.verification_rounds]
    return {
        "finding": [],
        "definition": [item.definition_id for item in result.definitions],
        "consultation": [],
        "verification": rounds,
        "panel": [panel.panel_id] if panel is not None else [],
    }


def load_thesis_context(run_dir: Path) -> ThesisContext:
    """Load the result, blackboard evidence and optional panel review."""
    run_dir = Path(run_dir)
    result = load_result(run_dir / "result.json")
    manifest = RunManifest.model_validate_json((run_dir / "run.json").read_text(encoding="utf-8"))
    board = Blackboard(run_dir / "blackboard.sqlite", run_id=manifest.run_id)
    try:
        findings = [
            Finding.model_validate(entry.payload) for entry in board.entries(kind="finding")
        ]
        consultations = [
            Consultation.model_validate(entry.payload)
            for entry in board.entries(kind="consultation")
        ]
    finally:
        board.close()
    panel = load_panel(run_dir)
    allowed = _allowed_refs(result, panel)
    allowed["finding"] = [item.finding_id for item in findings]
    allowed["consultation"] = [item.consultation_id for item in consultations]
    dissent = [item for consultation in consultations for item in consultation.dissent]
    if panel is not None:
        dissent.extend(panel.dissent)
    return ThesisContext(
        result=result,
        findings=findings,
        consultations=consultations,
        panel=panel,
        allowed=allowed,
        dissent=dissent,
    )


def validate_thesis(thesis: Thesis, context: ThesisContext) -> None:
    """Raise when a thesis claim or section cites an unknown object."""
    errors: list[str] = []
    claim_ids: set[str] = set()
    for claim in thesis.claims:
        if claim.claim_id in claim_ids:
            errors.append(f"duplicate claim ID {claim.claim_id!r}")
        claim_ids.add(claim.claim_id)
        for support in claim.support:
            if support.ref not in context.allowed[support.kind]:
                errors.append(
                    f"claim {claim.claim_id} cites unknown {support.kind} {support.ref!r}"
                )
    for section in thesis.sections:
        for claim_id in section.claim_ids:
            if claim_id not in claim_ids:
                errors.append(f"section {section.heading!r} cites unknown claim {claim_id!r}")
    if errors:
        raise ValueError("; ".join(errors))


def parse_thesis(text: str, context: ThesisContext) -> Thesis:
    """Parse and audit one thesis reply."""
    thesis = parse_model(text, Thesis)
    validate_thesis(thesis, context)
    return thesis


def build_prompt(context: ThesisContext) -> tuple[str, dict[str, str]]:
    """Render the thesis prompt and return its metadata."""
    prompt = PromptRegistry().render(
        "thesis",
        {
            "question": context.result.spec.question,
            "spec_json": context.result.spec.model_dump_json(indent=2),
            "definition_json": context.result.definitions[-1].model_dump_json(indent=2),
            "findings_json": json.dumps(
                [item.model_dump(mode="json") for item in context.findings],
                sort_keys=True,
            ),
            "consultations_json": json.dumps(
                [item.model_dump(mode="json") for item in context.consultations],
                sort_keys=True,
            ),
            "verification_json": json.dumps(
                [item.model_dump(mode="json") for item in context.result.verification_rounds],
                sort_keys=True,
            ),
            "panel_json": (
                context.panel.model_dump_json(indent=2) if context.panel is not None else "null"
            ),
            "dissent_json": json.dumps(context.dissent, sort_keys=True),
            "allowed_refs_json": json.dumps(context.allowed, sort_keys=True),
        },
    )
    metadata = {
        "run_id": context.result.run_id,
        "definition_id": context.result.definitions[-1].definition_id,
        "finding_ids": ",".join(item.finding_id for item in context.findings),
        "consultation_ids": ",".join(item.consultation_id for item in context.consultations),
        "panel_id": context.panel.panel_id if context.panel is not None else "",
        "verification_rounds": ",".join(
            str(item.round) for item in context.result.verification_rounds
        ),
        "dissent": json.dumps(context.dissent, sort_keys=True),
    }
    return prompt.text, metadata


def _writer_complete(
    llm: LLMClient,
    prompt_text: str,
    metadata: dict[str, str],
    events: EventSink | None,
) -> LLMResponse:
    """Call the writer, streaming deltas when the client supports it."""
    request = LLMRequest(
        task="writer",
        messages=[LLMMessage(role="user", content=prompt_text)],
        metadata=metadata,
    )
    if events is None:
        return llm.complete(request)
    buffer: list[tuple[str, str]] = []
    last = [time.monotonic()]

    def flush() -> None:
        for channel, text in buffer:
            events.emit(
                "delta",
                task="writer",
                label="thesis",
                channel=channel,
                text=text,
            )
        buffer.clear()
        last[0] = time.monotonic()

    def on_delta(text: str, channel: str = "content") -> None:
        if not text:
            return
        buffer.append((channel, text))
        if time.monotonic() - last[0] >= 0.25:
            flush()

    stream_method = getattr(llm, "stream_complete", None)
    try:
        if callable(stream_method):
            try:
                return stream_method(request, on_delta=on_delta)
            except StreamingUnsupportedError:
                pass
        return llm.complete(request)
    finally:
        flush()


def _generate_with_repair(
    llm: LLMClient,
    prompt_text: str,
    metadata: dict[str, str],
    context: ThesisContext,
    events: EventSink | None = None,
) -> tuple[Thesis, str | None, Usage]:
    """Call the writer, repairing one invalid reply."""
    response = _writer_complete(llm, prompt_text, metadata, events)
    try:
        return parse_thesis(response.text, context), response.model_profile, response.usage
    except ValueError as exc:
        repair = (
            prompt_text
            + "\n\nYour previous reply was rejected: "
            + str(exc)
            + "\nReturn corrected JSON only, using the allowed references."
        )
        repaired = _writer_complete(llm, repair, metadata, events)
        return (
            parse_thesis(repaired.text, context),
            repaired.model_profile,
            repaired.usage,
        )


def generate_thesis(
    run_dir: Path,
    llm: LLMClient,
    *,
    force: bool = False,
    events: EventSink | None = None,
) -> ThesisRecord:
    """Write ``thesis.json`` and ``thesis.md`` for one run."""
    run_dir = Path(run_dir)
    target = run_dir / "thesis.json"
    if target.exists() and not force:
        raise FileExistsError(f"{target} already exists; pass --force")
    context = load_thesis_context(run_dir)
    prompt_text, metadata = build_prompt(context)
    if events is not None:
        events.emit("thesis_start", run_id=context.result.run_id)
    thesis, model_profile, usage = _generate_with_repair(
        llm, prompt_text, metadata, context, events
    )
    record = ThesisRecord(
        thesis=thesis,
        run_id=context.result.run_id,
        generated_at=datetime.now(UTC),
        model_profile=model_profile,
        usage=usage,
    )
    target.write_text(
        json.dumps(record.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (run_dir / "thesis.md").write_text(render_thesis(record), encoding="utf-8")
    if events is not None:
        events.emit(
            "thesis_end",
            claims=len(thesis.claims),
            path=str(target),
        )
    return record


def render_thesis(record: ThesisRecord) -> str:
    """Render a thesis record as Markdown."""
    thesis = record.thesis
    lines = [
        f"# {thesis.title}",
        "",
        thesis.abstract,
        "",
    ]
    for section in thesis.sections:
        lines.extend([f"## {section.heading}", "", section.body, ""])
    lines.extend(["## Claims", "", "| ID | Claim | Support |", "|---|---|---|"])
    for claim in thesis.claims:
        support = ", ".join(f"{item.kind}:{item.ref}" for item in claim.support)
        lines.append(f"| `{claim.claim_id}` | {claim.statement} | {support} |")
    lines.append("")
    if thesis.limitations:
        lines.extend(["## Limitations", ""])
        lines.extend(f"- {item}" for item in thesis.limitations)
        lines.append("")
    if thesis.dissent:
        lines.extend(["## Dissent", ""])
        lines.extend(f"- {item}" for item in thesis.dissent)
        lines.append("")
    lines.extend(
        [
            "---",
            "",
            f"Generated from run `{record.run_id}` with "
            f"`{record.model_profile or 'unknown'}`. Every claim cites a recorded "
            "finding, definition, consultation, verification round or panel review.",
            "",
        ]
    )
    return "\n".join(lines)


def publish_thesis(
    run_dir: Path,
    root: Path | None = None,
) -> Path:
    """Copy the thesis and its provenance into a tracked snapshot directory.

    Args:
        run_dir: Completed run directory.
        root: Destination root; defaults to ``theses/`` at the project root.

    Returns:
        The snapshot directory.
    """
    source = Path(run_dir)
    destination = Path(root or project_root() / "theses") / source.name
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("thesis.md", "thesis.json", "panel.json", "audit.json"):
        item = source / name
        if item.exists():
            shutil.copy2(item, destination / name)
    return destination
