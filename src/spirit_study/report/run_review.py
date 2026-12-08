"""Build run-level blackboard payloads for the HTML review page."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.run import RunManifest
from spirit_study.pipeline.assemble import load_result


def discover_prepared_runs(root: Path) -> list[Path]:
    """Return every prepared run with a blackboard below ``root``."""
    root = Path(root)
    if not root.exists():
        return []
    return sorted(
        {
            path.parent
            for path in root.rglob("run.json")
            if (path.parent / "blackboard.sqlite").exists()
        }
    )


def _load_packs(run_dir: Path) -> list[dict[str, Any]]:
    """Load the frozen packs for one run, or an empty list when absent."""
    path = run_dir / "packs.json"
    if not path.exists():
        return []
    value = json.loads(path.read_text(encoding="utf-8"))
    return [item for item in value if isinstance(item, dict)]


def _pack_index(packs: list[dict[str, Any]]) -> dict[str, str]:
    """Map every occurrence ID to the pack that contains it."""
    index: dict[str, str] = {}
    for pack in packs:
        pack_id = str(pack.get("pack_id", ""))
        if not pack_id:
            continue
        for occurrence in pack.get("occurrences", []):
            occ_id = str(occurrence.get("occ_id", ""))
            if occ_id:
                index[occ_id] = pack_id
    return index


def _pack_summaries(manifest: RunManifest, packs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return pack descriptions, preferring the manifest summaries."""
    if manifest.packs:
        return [
            {
                "id": pack.pack_id,
                "tokens": pack.token_count,
                "passages": pack.passage_count,
                "occurrences": pack.occurrence_count,
                "prompt_chars": pack.prompt_chars,
            }
            for pack in manifest.packs
        ]
    return [
        {
            "id": str(pack.get("pack_id", "")),
            "tokens": int(pack.get("token_count", 0)),
            "passages": len(pack.get("passages", [])),
            "occurrences": len(pack.get("occurrences", [])),
            "prompt_chars": 0,
        }
        for pack in packs
    ]


def _packs_for(
    run_dir: Path,
    manifest: RunManifest,
    cache: dict[str, tuple[list[dict[str, Any]], dict[str, str]]] | None,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Load packs and their occurrence index, reusing identical frozen packs."""
    key = manifest.packs_hash
    if cache is not None and key in cache:
        return cache[key]
    packs = _load_packs(run_dir)
    value = (packs, _pack_index(packs))
    if cache is not None:
        cache[key] = value
    return value


def _entry_base(entry: Any) -> dict[str, Any]:
    """Return the fields shared by every blackboard-backed record."""
    return {
        "entry_id": entry.entry_id,
        "status": entry.status,
        "author": entry.author_agent,
        "model": entry.model_profile,
        "parent_id": entry.parent_id,
        "created_at": entry.created_at.isoformat(),
        "updated_at": entry.updated_at.isoformat(),
    }


def _question_pack(entry_id: str, pack_ids: set[str]) -> str | None:
    """Read the pack from a question entry ID such as ``question:pack-001:q1``."""
    prefix = "question:"
    if not entry_id.startswith(prefix):
        return None
    rest = entry_id[len(prefix) :]
    matches = [pack_id for pack_id in pack_ids if rest.startswith(f"{pack_id}:")]
    return max(matches, key=len) if matches else None


def _id_packs(finding_id: str, pack_ids: set[str]) -> list[str]:
    """Infer a pack from a finding ID when its evidence has no pack mapping."""
    return sorted(
        (pack_id for pack_id in pack_ids if pack_id in finding_id),
        key=len,
        reverse=True,
    )[:1]


def _evidence_packs(evidence: list[dict[str, Any]], occurrence_pack: dict[str, str]) -> list[str]:
    """Return the packs that contain a finding's cited occurrences."""
    packs: list[str] = []
    for item in evidence:
        pack_id = occurrence_pack.get(str(item.get("ref", "")))
        if pack_id and pack_id not in packs:
            packs.append(pack_id)
    return packs


def _finding_records(
    board: Blackboard,
    pack_ids: set[str],
    occurrence_pack: dict[str, str],
) -> list[dict[str, Any]]:
    """Return every raw finding with its pack attribution."""
    records: list[dict[str, Any]] = []
    for entry in board.entries(kind="finding"):
        payload = entry.payload
        evidence = [item for item in payload.get("evidence") or [] if isinstance(item, dict)]
        finding_id = str(payload.get("finding_id", entry.entry_id))
        packs = _evidence_packs(evidence, occurrence_pack) or _id_packs(finding_id, pack_ids)
        records.append(
            {
                **_entry_base(entry),
                "finding_id": finding_id,
                "analyst": str(payload.get("analyst", entry.author_agent)),
                "claim": str(payload.get("claim", "")),
                "confidence": str(payload.get("confidence", "")),
                "method": str(payload.get("method", "")),
                "stats": payload.get("stats") or {},
                "caveats": [str(item) for item in payload.get("caveats") or []],
                "evidence": evidence,
                "packs": packs,
            }
        )
    return records


def _question_records(board: Blackboard, pack_ids: set[str]) -> list[dict[str, Any]]:
    """Return every analyst question with its pack attribution."""
    records: list[dict[str, Any]] = []
    for entry in board.entries(kind="question"):
        payload = entry.payload
        records.append(
            {
                **_entry_base(entry),
                "question_id": str(payload.get("question_id", entry.entry_id)),
                "pack": _question_pack(entry.entry_id, pack_ids),
                "complexity": str(payload.get("complexity", "")),
                "confidence": str(payload.get("confidence", "")),
                "disagreement": bool(payload.get("disagreement", False)),
                "why": str(payload.get("why_it_matters", "")),
                "evidence": [
                    item for item in payload.get("evidence_refs") or [] if isinstance(item, dict)
                ],
            }
        )
    return records


def _consultation_records(board: Blackboard) -> list[dict[str, Any]]:
    """Return every consultation with its full transcript."""
    records: list[dict[str, Any]] = []
    for entry in board.entries(kind="consultation"):
        payload = entry.payload
        records.append(
            {
                **_entry_base(entry),
                "consultation_id": str(payload.get("consultation_id", entry.entry_id)),
                "question_id": str(payload.get("question_id", "")),
                "participants": [str(item) for item in payload.get("participants") or []],
                "model_profiles": [str(item) for item in payload.get("model_profiles") or []],
                "panel_runner": str(payload.get("panel_runner", "unknown")),
                "transcript": [
                    item for item in payload.get("transcript") or [] if isinstance(item, dict)
                ],
                "conclusion": str(payload.get("conclusion", "")),
                "confidence": str(payload.get("confidence", "")),
                "dissent": [str(item) for item in payload.get("dissent") or []],
            }
        )
    return records


def _decision_records(board: Blackboard) -> list[dict[str, Any]]:
    """Return every decision entry, classified as a definition, verdict or other."""
    records: list[dict[str, Any]] = []
    for entry in board.entries(kind="decision"):
        payload = entry.payload
        if "definition_id" in payload:
            record_kind = "definition"
        elif "checks" in payload or "blocking_issues" in payload:
            record_kind = "verification"
        else:
            record_kind = "other"
        records.append(
            {
                **_entry_base(entry),
                "record_kind": record_kind,
                "payload": payload,
            }
        )
    return records


def _flatten_definition(record: dict[str, Any]) -> dict[str, Any]:
    """Expose definition payload fields alongside entry metadata."""
    payload = record["payload"]
    return {
        **{key: value for key, value in record.items() if key != "payload"},
        **payload,
    }


def _result(run_dir: Path) -> Any | None:
    """Load ``result.json`` when the run has been assembled."""
    path = run_dir / "result.json"
    return load_result(path) if path.exists() else None


def _json_file(path: Path) -> dict[str, Any] | None:
    """Load an optional JSON artefact."""
    if not path.exists():
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) else None


def _link_consultations(
    questions: list[dict[str, Any]],
    consultations: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
) -> None:
    """Attach each question's answer and error to the question record."""
    by_entry = {item["entry_id"]: item for item in consultations}
    by_parent = {item["parent_id"]: item for item in consultations if item["parent_id"]}
    errors = {
        item["parent_id"]: item["payload"].get("error")
        for item in decisions
        if item["parent_id"] and item["payload"].get("error")
    }
    for question in questions:
        consultation = by_entry.get(question.get("consultation_entry_id", ""))
        if consultation is None:
            consultation = by_parent.get(question["entry_id"])
        if consultation is not None:
            consultation["pack"] = question["pack"]
            question["consultation_entry_id"] = consultation["entry_id"]
            question["consultation_id"] = consultation["consultation_id"]
            question["answer"] = consultation["conclusion"]
            question["answer_confidence"] = consultation["confidence"]
        else:
            question["consultation_id"] = None
            question["answer"] = None
            question["answer_confidence"] = None
        question["error"] = errors.get(question["entry_id"])


def _annotate_citations(
    findings: list[dict[str, Any]],
    definitions: list[dict[str, Any]],
    final_definition: Any | None,
) -> dict[str, Any] | None:
    """Mark citations and return the final definition prepared for the page."""
    final_ids = set(final_definition.supporting_findings) if final_definition is not None else set()
    finding_packs = {finding["finding_id"]: finding["packs"] for finding in findings}
    for finding in findings:
        finding["cited"] = finding["finding_id"] in final_ids
    for definition in definitions:
        cited = [str(item) for item in definition.get("supporting_findings") or []]
        definition["finding_count"] = len(cited)
        definition["occurrence_count"] = len(definition.get("supporting_occurrences") or [])
        definition["packs"] = sorted(
            {pack for finding_id in cited for pack in finding_packs.get(finding_id, [])}
        )
        definition["uncited_count"] = max(0, len(findings) - len(cited))
    if final_definition is None:
        return None
    final = final_definition.model_dump(mode="json")
    cited = [str(item) for item in final_definition.supporting_findings]
    final["finding_count"] = len(cited)
    final["occurrence_count"] = len(final_definition.supporting_occurrences)
    final["packs"] = sorted(
        {pack for finding_id in cited for pack in finding_packs.get(finding_id, [])}
    )
    final["uncited_count"] = max(0, len(findings) - len(cited))
    return final


def _verification_records(
    result: Any | None, findings: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Return verification rounds annotated with each check's target packs."""
    if result is None:
        return []
    packs = {finding["finding_id"]: finding["packs"] for finding in findings}
    rounds: list[dict[str, Any]] = []
    for verification in result.verification_rounds:
        record = verification.model_dump(mode="json")
        for check in record.get("checks", []):
            check["target_packs"] = (
                packs.get(check.get("target_id", ""), [])
                if check.get("target_kind") == "finding"
                else []
            )
        rounds.append(record)
    return rounds


def _run_summary(
    manifest: RunManifest, result: Any | None, blackboard_entries: int
) -> dict[str, Any]:
    """Return the overview fields shown above every run view."""
    usage = result.usage_total.model_dump(mode="json") if result else None
    wall = 0.0
    if result is not None and result.stages:
        wall = max(
            0.0,
            (
                max(item.finished_at for item in result.stages)
                - min(item.started_at for item in result.stages)
            ).total_seconds(),
        )
    return {
        "run_id": manifest.run_id,
        "driver": result.driver if result else None,
        "created_at": manifest.created_at.isoformat(),
        "occurrences": manifest.occurrence_count,
        "spec_hash": manifest.spec_hash,
        "packs_hash": manifest.packs_hash,
        "usage": usage,
        "wall_seconds": wall,
        "human_reviewed": result.human_reviewed if result else False,
        "blackboard_entries": blackboard_entries,
        "prompts": [
            {
                "name": prompt.name,
                "version": prompt.version,
                "rendered_hash": prompt.rendered_hash,
                "path": prompt.path,
            }
            for prompt in manifest.prompts
        ],
    }


def build_run_payload(
    run_dir: Path,
    pack_cache: dict[str, tuple[list[dict[str, Any]], dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """Build the review payload for one prepared run.

    Args:
        run_dir: A directory holding ``run.json`` and usually a blackboard.
        pack_cache: Optional frozen-pack cache keyed by ``packs_hash``.

    Returns:
        Findings, questions, consultations, decisions and result data.
    """
    run_dir = Path(run_dir)
    manifest = RunManifest.model_validate_json((run_dir / "run.json").read_text(encoding="utf-8"))
    packs, occurrence_pack = _packs_for(run_dir, manifest, pack_cache)
    pack_ids = {str(pack.get("pack_id", "")) for pack in packs if pack.get("pack_id")}
    pack_ids.update(pack.pack_id for pack in manifest.packs if pack.pack_id)
    blackboard_path = run_dir / "blackboard.sqlite"
    if blackboard_path.exists():
        board = Blackboard(blackboard_path, run_id=manifest.run_id)
        findings = _finding_records(board, pack_ids, occurrence_pack)
        questions = _question_records(board, pack_ids)
        consultations = _consultation_records(board)
        decisions = _decision_records(board)
        entry_count = board.count()
        board.close()
    else:
        findings, questions, consultations, decisions = [], [], [], []
        entry_count = 0
    result = _result(run_dir)
    summary = _run_summary(manifest, result, entry_count)

    _link_consultations(questions, consultations, decisions)
    definitions = [
        _flatten_definition(item) for item in decisions if item["record_kind"] == "definition"
    ]
    final_definition = result.definitions[-1] if result is not None and result.definitions else None
    final_payload = _annotate_citations(findings, definitions, final_definition)
    for index, definition in enumerate(definitions):
        definition["is_final"] = (
            final_definition is not None
            and definition.get("definition_id") == final_definition.definition_id
            and index == len(definitions) - 1
        )
    return {
        **summary,
        "path": str(run_dir),
        "packs": _pack_summaries(manifest, packs),
        "findings": findings,
        "questions": questions,
        "consultations": consultations,
        "decisions": decisions,
        "definitions": definitions,
        "verifications": _verification_records(result, findings),
        "final_definition": final_payload,
        "panel": _json_file(run_dir / "panel.json"),
        "thesis": _json_file(run_dir / "thesis.json"),
        "unresolved": (list(result.unresolved_disputes) if result is not None else []),
    }


def build_run_payloads(run_paths: list[Path]) -> list[dict[str, Any]]:
    """Build payloads for several runs, newest first and sharing frozen packs."""
    cache: dict[str, tuple[list[dict[str, Any]], dict[str, str]]] = {}
    payloads = [
        build_run_payload(path, cache) for path in sorted({Path(item) for item in run_paths})
    ]
    return sorted(
        payloads,
        key=lambda item: (str(item["created_at"]), str(item["path"])),
        reverse=True,
    )
