"""Audit a completed run, its panel review and its thesis."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.result import StudyResult
from spirit_study.contracts.run import RunManifest
from spirit_study.contracts.thesis import ThesisRecord
from spirit_study.pipeline.assemble import load_result, validate_result
from spirit_study.pipeline.panel import load_panel
from spirit_study.pipeline.thesis import load_thesis_context, validate_thesis
from spirit_study.store.db import connect

ABSENCE_MARKERS = re.compile(r"\b(no|never|absent|absence|lacks|lacking|without|none)\b", re.I)


@dataclass(frozen=True)
class AuditReport:
    """The outcome of one audit."""

    run_id: str
    generated_at: str
    errors: tuple[str, ...]
    checks: tuple[str, ...]

    @property
    def valid(self) -> bool:
        """Return whether the audit found no errors."""
        return not self.errors


def _absence_claim(statement: str) -> bool:
    """Return whether a statement makes an absence-style claim."""
    return ABSENCE_MARKERS.search(statement) is not None


def _audit_thesis(run_dir: Path, errors: list[str], checks: list[str]) -> None:
    """Audit the thesis when one exists."""
    path = run_dir / "thesis.json"
    if not path.exists():
        checks.append("thesis: not present")
        return
    record = ThesisRecord.model_validate_json(path.read_text(encoding="utf-8"))
    context = load_thesis_context(run_dir)
    try:
        validate_thesis(record.thesis, context)
    except ValueError as exc:
        errors.append(f"thesis: {exc}")
    checks.append(
        f"thesis: {len(record.thesis.claims)} claims, {len(record.thesis.sections)} sections"
    )
    missing = sorted(set(context.dissent) - set(record.thesis.dissent))
    if missing:
        errors.append("thesis omits recorded dissent: " + "; ".join(missing))
    for claim in record.thesis.claims:
        if not _absence_claim(claim.statement):
            continue
        if not any(item.kind in {"finding", "verification"} for item in claim.support):
            errors.append(
                f"thesis claim {claim.claim_id} makes an absence claim without "
                "finding or verification support"
            )


def _audit_panel(
    run_dir: Path,
    result: StudyResult,
    errors: list[str],
    checks: list[str],
) -> None:
    """Audit the final panel review when one exists."""
    panel = load_panel(run_dir)
    if panel is None:
        checks.append("panel: not present")
        return
    definition_id = result.definitions[-1].definition_id
    if panel.definition_id != definition_id:
        errors.append(
            f"panel reviews {panel.definition_id!r}, but the result definition is {definition_id!r}"
        )
    if not panel.participants or not panel.model_profiles:
        errors.append("panel has no participants or model profiles")
    checks.append(f"panel: {panel.verdict} · {len(panel.transcript)} transcript messages")


def audit_run(
    run_dir: Path,
    connection: sqlite3.Connection | None = None,
) -> AuditReport:
    """Audit the result, panel and thesis for one run.

    Args:
        run_dir: Completed run directory.
        connection: Optional existing corpus connection, useful for tests.
    """
    run_dir = Path(run_dir)
    errors: list[str] = []
    checks: list[str] = []
    manifest = RunManifest.model_validate_json((run_dir / "run.json").read_text(encoding="utf-8"))
    result_path = run_dir / "result.json"
    if not result_path.exists():
        return AuditReport(
            run_id=manifest.run_id,
            generated_at=datetime.now(UTC).isoformat(),
            errors=("result.json is missing",),
            checks=(),
        )
    result = load_result(result_path)
    board = Blackboard(run_dir / "blackboard.sqlite", run_id=manifest.run_id)
    own_connection = connection is None
    corpus = connect() if connection is None else connection
    try:
        errors.extend(validate_result(result, corpus, board))
        checks.append(
            f"result: {len(result.definitions)} definitions, "
            f"{len(result.verification_rounds)} verification rounds"
        )
        findings = board.entries(kind="finding")
        checks.append(f"blackboard: {len(findings)} findings")
    finally:
        board.close()
        if own_connection:
            corpus.close()
    _audit_panel(run_dir, result, errors, checks)
    _audit_thesis(run_dir, errors, checks)
    report = AuditReport(
        run_id=manifest.run_id,
        generated_at=datetime.now(UTC).isoformat(),
        errors=tuple(errors),
        checks=tuple(checks),
    )
    (run_dir / "audit.json").write_text(
        json.dumps(
            {
                "run_id": report.run_id,
                "generated_at": report.generated_at,
                "valid": report.valid,
                "checks": list(report.checks),
                "errors": list(report.errors),
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return report
