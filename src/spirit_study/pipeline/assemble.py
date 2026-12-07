"""Validate and persist a study result."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from spirit_study.contracts.blackboard import BlackboardProtocol
from spirit_study.contracts.result import StudyResult
from spirit_study.pipeline.prepare import content_hash


def load_result(path: Path) -> StudyResult:
    """Load and validate ``result.json``."""
    return StudyResult.model_validate_json(path.read_text(encoding="utf-8"))


def write_result(result: StudyResult, path: Path) -> None:
    """Write a result as stable JSON."""
    path.write_text(
        json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def result_content_hash(result: StudyResult) -> str:
    """Hash the research content, excluding timings and approval metadata."""
    payload = result.model_dump(mode="json", exclude={"stages"})
    spec = payload.get("spec")
    if isinstance(spec, dict):
        spec.pop("approved_at", None)
    return content_hash(payload)


def _finding_ids(blackboard: BlackboardProtocol) -> set[str]:
    """Return the finding IDs recorded on the blackboard."""
    ids: set[str] = set()
    for entry in blackboard.entries(kind="finding"):
        value = entry.payload.get("finding_id")
        if isinstance(value, str):
            ids.add(value)
        if entry.entry_id.startswith("finding:"):
            ids.add(entry.entry_id.removeprefix("finding:"))
    return ids


def _definition_ids(
    blackboard: BlackboardProtocol,
    result: StudyResult,
) -> set[str]:
    """Return final and superseded definition IDs known to the run."""
    ids = {definition.definition_id for definition in result.definitions}
    for entry in blackboard.entries(kind="decision"):
        value = entry.payload.get("definition_id")
        if isinstance(value, str):
            ids.add(value)
        if entry.entry_id.startswith("definition:"):
            suffix = entry.entry_id.removeprefix("definition:")
            ids.add(suffix)
            if ":r" in suffix:
                ids.add(suffix.rsplit(":r", 1)[0])
    return ids


def _consultation_ids(blackboard: BlackboardProtocol) -> set[str]:
    """Return the consultation IDs recorded on the blackboard."""
    ids: set[str] = set()
    for entry in blackboard.entries(kind="consultation"):
        value = entry.payload.get("consultation_id")
        if isinstance(value, str):
            ids.add(value)
        if entry.entry_id.startswith("consultation:"):
            ids.add(entry.entry_id.removeprefix("consultation:"))
    return ids


def validate_result(
    result: StudyResult,
    connection: sqlite3.Connection,
    blackboard: BlackboardProtocol,
) -> list[str]:
    """Return a list of validation errors; an empty list means the result is valid."""
    errors: list[str] = []
    if not result.spec.approved_by_human:
        errors.append("spec is not approved")
    if not result.definitions:
        errors.append("result has no definitions")
    if not result.verification_rounds:
        errors.append("result has no verification rounds")

    findings = _finding_ids(blackboard)
    consultations = _consultation_ids(blackboard)
    definition_ids = _definition_ids(blackboard, result)
    for definition in result.definitions:
        for finding_id in definition.supporting_findings:
            if finding_id not in findings:
                errors.append(
                    f"definition {definition.definition_id} cites missing finding {finding_id}"
                )
        for consultation_id in definition.supporting_consultations:
            if consultation_id not in consultations:
                errors.append(
                    f"definition {definition.definition_id} cites missing consultation "
                    f"{consultation_id}"
                )
        for occurrence_id in definition.supporting_occurrences:
            row = connection.execute(
                "SELECT 1 FROM token WHERE occ_key = ?", (occurrence_id,)
            ).fetchone()
            if row is None:
                errors.append(
                    f"definition {definition.definition_id} cites missing occurrence "
                    f"{occurrence_id}"
                )
    for round_record in result.verification_rounds:
        for check in round_record.checks:
            if check.target_kind == "finding" and check.target_id not in findings:
                errors.append(f"verification cites missing finding {check.target_id}")
            if check.target_kind == "definition" and check.target_id not in definition_ids:
                errors.append(f"verification cites missing definition {check.target_id}")
    return errors
