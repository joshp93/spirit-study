"""Render raw analyst findings against the validated conclusion of a run."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.run import RunManifest
from spirit_study.contracts.verification import Verification
from spirit_study.pipeline.assemble import load_result
from spirit_study.report.compare import discover_runs


@dataclass(frozen=True)
class FindingRecord:
    """One raw finding as written to the blackboard."""

    entry_id: str
    finding_id: str
    analyst: str
    model_profile: str | None
    status: str
    confidence: str
    method: str
    claim: str
    evidence: tuple[dict[str, Any], ...]
    caveats: tuple[str, ...]


@dataclass(frozen=True)
class RunFindings:
    """Raw findings and validated conclusions for one run."""

    run_id: str
    path: Path
    driver: str | None
    findings: tuple[FindingRecord, ...]
    questions: tuple[dict[str, Any], ...]
    consultations: tuple[dict[str, Any], ...]
    definition: Definition | None
    verification_rounds: tuple[Verification, ...]
    unresolved: tuple[str, ...]


def _finding_record(entry: Any) -> FindingRecord:
    """Convert one blackboard entry into a raw finding record."""
    payload = entry.payload
    evidence = payload.get("evidence")
    caveats = payload.get("caveats")
    return FindingRecord(
        entry_id=entry.entry_id,
        finding_id=str(payload.get("finding_id", entry.entry_id)),
        analyst=str(payload.get("analyst", entry.author_agent)),
        model_profile=entry.model_profile,
        status=entry.status,
        confidence=str(payload.get("confidence", "")),
        method=str(payload.get("method", "")),
        claim=str(payload.get("claim", "")),
        evidence=tuple(
            item for item in evidence or [] if isinstance(item, dict)
        ),
        caveats=tuple(str(item) for item in caveats or []),
    )


def load_run_findings(run_path: Path) -> RunFindings:
    """Load raw findings and the final artefacts from one run directory.

    Args:
        run_path: A prepared run directory.

    Returns:
        The findings, questions, consultations and final result, if present.
    """
    run_path = Path(run_path)
    manifest = RunManifest.model_validate_json(
        (run_path / "run.json").read_text(encoding="utf-8")
    )
    findings: tuple[FindingRecord, ...] = ()
    questions: tuple[dict[str, Any], ...] = ()
    consultations: tuple[dict[str, Any], ...] = ()
    blackboard_path = run_path / "blackboard.sqlite"
    if blackboard_path.exists():
        board = Blackboard(blackboard_path, run_id=manifest.run_id)
        findings = tuple(
            _finding_record(entry) for entry in board.entries(kind="finding")
        )
        questions = tuple(
            entry.payload for entry in board.entries(kind="question")
        )
        consultations = tuple(
            entry.payload for entry in board.entries(kind="consultation")
        )
        board.close()
    result = None
    result_path = run_path / "result.json"
    if result_path.exists():
        result = load_result(result_path)
    return RunFindings(
        run_id=manifest.run_id,
        path=run_path,
        driver=result.driver if result else None,
        findings=findings,
        questions=questions,
        consultations=consultations,
        definition=(
            result.definitions[-1]
            if result is not None and result.definitions
            else None
        ),
        verification_rounds=(
            tuple(result.verification_rounds) if result is not None else ()
        ),
        unresolved=(
            tuple(result.unresolved_disputes) if result is not None else ()
        ),
    )


def discover_finding_runs(root: Path) -> list[Path]:
    """Return completed run directories below a comparison root."""
    return discover_runs(Path(root))


def _cell(value: object) -> str:
    """Escape one Markdown table cell."""
    return " ".join(str(value).split()).replace("|", "\\|")


def _evidence_refs(finding: FindingRecord) -> str:
    """Render evidence refs for one finding."""
    refs = [
        f"{item.get('kind', '')}:{item.get('ref', '')}"
        for item in finding.evidence
    ]
    return "<br>".join(_cell(ref) for ref in refs) or "—"


def _evidence_count(finding: FindingRecord) -> int:
    """Return the number of evidence references."""
    return len(finding.evidence)


def _blocking_count(run: RunFindings) -> int:
    """Return the number of blocking issues across verification rounds."""
    return sum(len(item.blocking_issues) for item in run.verification_rounds)


def _definition_section(run: RunFindings) -> list[str]:
    """Render the final definition and its citation comparison."""
    if run.definition is None:
        return ["## Final definition", "", "No result.json or definition found.", ""]
    definition = run.definition
    raw_ids = {finding.finding_id for finding in run.findings}
    cited = set(definition.supporting_findings)
    uncited = [
        finding for finding in run.findings if finding.finding_id not in cited
    ]
    missing = sorted(cited - raw_ids)
    lines = [
        "## Final definition",
        "",
        f"- **ID:** `{definition.definition_id}`",
        f"- **Sense label:** {definition.sense_label}",
        f"- **Scope:** {definition.scope}",
        f"- **Confidence:** {definition.confidence}",
        f"- **Source:** {definition.source}",
        f"- **Statement:** {definition.statement}",
        f"- **Supporting findings:** {len(definition.supporting_findings)}",
        f"- **Supporting occurrences:** {len(definition.supporting_occurrences)}",
        "",
    ]
    if definition.supporting_occurrences:
        lines.extend(
            [
                "<details><summary>Supporting occurrence IDs</summary>",
                "",
                *(
                    f"- `{item}`"
                    for item in definition.supporting_occurrences
                ),
                "",
                "</details>",
                "",
            ]
        )
    if definition.alternatives_considered:
        lines.extend(
            [
                "**Alternatives considered:**",
                "",
                *(f"- {item}" for item in definition.alternatives_considered),
                "",
            ]
        )
    lines.extend(
        [
            f"### Raw findings not cited by the definition ({len(uncited)})",
            "",
        ]
    )
    if uncited:
        lines.extend(
            ["| Finding ID | Analyst | Confidence | Claim |", "|---|---|---|---|"]
        )
        for finding in uncited:
            lines.append(
                f"| `{_cell(finding.finding_id)}` | {_cell(finding.analyst)} | "
                f"{_cell(finding.confidence)} | {_cell(finding.claim)} |"
            )
    else:
        lines.append("Every raw finding is cited by the final definition.")
    lines.append("")
    if missing:
        lines.extend(
            [
                "### Definition citations not found in the raw findings",
                "",
                *(f"- `{item}`" for item in missing),
                "",
            ]
        )
    return lines


def _verification_section(run: RunFindings) -> list[str]:
    """Render verification rounds and their checks."""
    if not run.verification_rounds:
        return ["## Verification", "", "No verification rounds found.", ""]
    lines = ["## Verification", ""]
    for verification in run.verification_rounds:
        lines.extend(
            [
                f"### Round {verification.round}",
                "",
                f"- Blocking issues: {len(verification.blocking_issues)}",
                f"- Verifier context: `{verification.verifier_context_id}`",
                "",
            ]
        )
        if verification.checks:
            lines.extend(
                [
                    "| Target | Verdict | Reason |",
                    "|---|---|---|",
                ]
            )
            for check in verification.checks:
                lines.append(
                    f"| {_cell(check.target_kind)}:`{_cell(check.target_id)}` | "
                    f"{_cell(check.verdict)} | {_cell(check.reason)} |"
                )
            lines.append("")
        if verification.blocking_issues:
            lines.append("**Blocking issues:**")
            lines.append("")
            lines.extend(
                f"- {item}" for item in verification.blocking_issues
            )
            lines.append("")
        lines.extend([f"**Summary:** {verification.summary}", ""])
    return lines


def _run_section(run: RunFindings) -> list[str]:
    """Render one complete run."""
    definition_id = (
        run.definition.definition_id if run.definition is not None else "—"
    )
    lines = [
        f"## `{run.path}`",
        "",
        f"- **Driver:** `{run.driver or 'unknown'}`",
        f"- **Run ID:** `{run.run_id}`",
        f"- **Raw findings:** {len(run.findings)}",
        f"- **Analyst questions:** {len(run.questions)}",
        f"- **Consultations:** {len(run.consultations)}",
        f"- **Final definition:** `{definition_id}`",
        f"- **Verification rounds:** {len(run.verification_rounds)}",
        f"- **Blocking issues:** {_blocking_count(run)}",
        f"- **Unresolved disputes:** {len(run.unresolved)}",
        "",
        "### Raw findings",
        "",
    ]
    if run.findings:
        lines.extend(
            [
                "| # | Finding ID | Analyst | Confidence | Method | Evidence | Claim |",
                "|---:|---|---|---|---|---:|---|",
            ]
        )
        for index, finding in enumerate(run.findings, start=1):
            lines.append(
                f"| {index} | `{_cell(finding.finding_id)}` | "
                f"{_cell(finding.analyst)} | {_cell(finding.confidence)} | "
                f"{_cell(finding.method)} | {_evidence_count(finding)} | "
                f"{_cell(finding.claim)} |"
            )
        lines.append("")
        lines.extend(["### Evidence refs", ""])
        for finding in run.findings:
            lines.append(
                f"- `{finding.finding_id}`: {_evidence_refs(finding)}"
            )
        lines.append("")
    else:
        lines.extend(["No raw findings on the blackboard.", ""])
    if run.questions:
        lines.extend(
            [
                "### Analyst questions",
                "",
                "| Question ID | Complexity | Confidence | Disagreement | "
                "Why it matters | Evidence |",
                "|---|---|---|---|---|---|",
            ]
        )
        for question in run.questions:
            evidence = [
                f"{item.get('kind', '')}:{item.get('ref', '')}"
                for item in question.get("evidence_refs") or []
                if isinstance(item, dict)
            ]
            lines.append(
                f"| `{_cell(question.get('question_id', ''))}` | "
                f"{_cell(question.get('complexity', ''))} | "
                f"{_cell(question.get('confidence', ''))} | "
                f"{question.get('disagreement', False)} | "
                f"{_cell(question.get('why_it_matters', ''))} | "
                f"{'<br>'.join(_cell(ref) for ref in evidence) or '—'} |"
            )
        lines.append("")
    if run.consultations:
        lines.extend(["### Consultations", ""])
        for consultation in run.consultations:
            participants = ", ".join(
                str(item) for item in consultation.get("participants") or []
            )
            profiles = ", ".join(
                str(item) for item in consultation.get("model_profiles") or []
            )
            lines.extend(
                [
                    f"#### `{consultation.get('consultation_id', '')}`",
                    "",
                    f"- **Question:** `{consultation.get('question_id', '')}`",
                    f"- **Panel runner:** {consultation.get('panel_runner', 'unknown')}",
                    f"- **Conclusion:** {consultation.get('conclusion', '')}",
                    f"- **Confidence:** {consultation.get('confidence', '')}",
                    f"- **Participants:** {participants or '—'}",
                    f"- **Model profiles:** {profiles or '—'}",
                ]
            )
            dissent = [
                str(item) for item in consultation.get("dissent") or []
            ]
            if dissent:
                lines.extend(["", "**Dissent:**", ""])
                lines.extend(f"- {item}" for item in dissent)
            transcript = [
                item
                for item in consultation.get("transcript") or []
                if isinstance(item, dict)
            ]
            if transcript:
                lines.extend(
                    [
                        "",
                        f"<details><summary>Transcript ({len(transcript)} messages)</summary>",
                        "",
                    ]
                )
                for message in transcript:
                    lines.extend(
                        [
                            f"**{message.get('speaker', 'speaker')}:** "
                            f"{message.get('content', '')}",
                            "",
                        ]
                    )
                lines.extend(["</details>", ""])
            lines.append("")
    elif run.questions:
        lines.extend(
            [
                "### Consultations",
                "",
                "No consultation entries were recorded. The baseline runs use "
                "`--consult off`, so these questions remain unresolved.",
                "",
            ]
        )
    lines.extend(_definition_section(run))
    lines.extend(_verification_section(run))
    return lines


def render_markdown(runs: list[RunFindings]) -> str:
    """Render raw findings and validated conclusions as Markdown."""
    lines = [
        "# Analyst findings and validated conclusions",
        "",
        f"Generated: `{datetime.now(UTC).isoformat()}`",
        "",
    ]
    if len(runs) > 1:
        lines.extend(
            [
                "## Run index",
                "",
                "| Run | Driver | Findings | Questions | Definition | Rounds | Blocking |",
                "|---|---|---:|---:|---|---:|---:|",
            ]
        )
        for run in runs:
            definition_id = (
                run.definition.definition_id
                if run.definition is not None
                else "—"
            )
            lines.append(
                f"| `{run.path}` | {run.driver or '—'} | "
                f"{len(run.findings)} | {len(run.questions)} | "
                f"`{definition_id}` | {len(run.verification_rounds)} | "
                f"{_blocking_count(run)} |"
            )
        lines.append("")
    for run in runs:
        lines.extend(_run_section(run))
        lines.append("")
    return "\n".join(lines)


def _run_payload(run: RunFindings) -> dict[str, Any]:
    """Convert one run's findings and conclusions into JSON-safe data."""
    return {
        "run_id": run.run_id,
        "path": str(run.path),
        "driver": run.driver,
        "findings": [asdict(finding) for finding in run.findings],
        "questions": list(run.questions),
        "consultations": list(run.consultations),
        "definition": (
            run.definition.model_dump(mode="json")
            if run.definition is not None
            else None
        ),
        "verification_rounds": [
            item.model_dump(mode="json") for item in run.verification_rounds
        ],
        "unresolved": list(run.unresolved),
    }


def write_markdown_report(runs: list[RunFindings], path: Path) -> None:
    """Write the findings report as Markdown."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(runs), encoding="utf-8")


def write_json_report(runs: list[RunFindings], path: Path) -> None:
    """Write the findings report as stable JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            [_run_payload(run) for run in runs],
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
