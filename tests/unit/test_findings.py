from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.finding import EvidenceRef, Finding
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack, RunManifest
from spirit_study.drivers.fake import FakeDriver
from spirit_study.pipeline.assemble import write_result
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry
from spirit_study.report.findings import (
    discover_finding_runs,
    load_run_findings,
    render_markdown,
    write_json_report,
)


def make_pack() -> Pack:
    """Build one pack containing one focus occurrence."""
    occurrence = Occurrence(
        occ_id="occ-1",
        lexeme_key="pneuma",
        strong_base="G4151",
        editor_sense_hint="G",
        text_type="NKO",
        book_osis="Jhn",
        chapter=3,
        verse=8,
        word_index=1,
        ref_eng="Jhn.3.8",
        surface="πνεῦμα",
        normalized="πνευμα",
        transliteration="pneuma",
        gloss="spirit",
        morphology="N-NSN",
        corpus_section="Gospels",
        source_file="TAGNT",
        source_line=1,
    )
    passage = Passage(
        passage_id="passage-1",
        corpus="greek_nt",
        book_osis="Jhn",
        start_ref="JHN 3:8!1",
        end_ref="JHN 3:8!5",
        clause_ids=["greek_nt:c1"],
        context_source="macula",
        text="τὸ πνεῦμα ὅπου θέλει πνεῖ",
        token_count=5,
        occurrence_ids=[occurrence.occ_id],
    )
    return Pack(
        pack_id="pack-001",
        token_count=5,
        passages=[passage],
        occurrences=[occurrence],
    )


def make_context(tmp_path: Path, board: Blackboard) -> DriverContext:
    """Build a deterministic driver context."""
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=default_spec(approved=True),
        blackboard_path=board.path,
        packs=[make_pack()],
        prompts=PromptRegistry(),
        llm=FakeLLM(),
        blackboard=board,
    )


def make_run(tmp_path: Path) -> Blackboard:
    """Write a complete run with one extra uncited finding."""
    board = Blackboard(tmp_path / "blackboard.sqlite", run_id="run-1")
    result = asyncio.run(FakeDriver().run(make_context(tmp_path, board)))
    write_result(result, tmp_path / "result.json")
    uncited = Finding(
        finding_id="uncited-finding",
        analyst="analyst-extra",
        claim="An uncited observation.",
        evidence=[EvidenceRef(kind="occurrence", ref="occ-1")],
        confidence="low",
        method="llm-interpretation",
    )
    entry = board.add(
        "finding:uncited-finding",
        "finding",
        "analyst-extra",
        uncited.model_dump(mode="json"),
    )
    board.resolve(entry.entry_id, {})
    manifest = RunManifest(
        run_id="run-1",
        created_at=datetime.now(UTC),
        spec=default_spec(approved=True),
        spec_hash="spec-hash",
        packs_hash="packs-hash",
        occurrence_count=1,
    )
    (tmp_path / "run.json").write_text(
        manifest.model_dump_json(), encoding="utf-8"
    )
    return board


def test_findings_report_compares_raw_and_cited(tmp_path: Path) -> None:
    board = make_run(tmp_path)
    run = load_run_findings(tmp_path)

    assert run.driver == "fake"
    assert len(run.findings) == 2
    assert run.definition is not None
    assert len(run.verification_rounds) == 1

    markdown = render_markdown([run])

    assert "## Final definition" in markdown
    assert "### Raw findings" in markdown
    assert "uncited-finding" in markdown
    assert "Raw findings not cited by the definition (1)" in markdown
    assert "## Verification" in markdown
    board.close()


def test_findings_json_report(tmp_path: Path) -> None:
    board = make_run(tmp_path)
    run = load_run_findings(tmp_path)
    target = tmp_path / "findings.json"

    write_json_report([run], target)

    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload[0]["driver"] == "fake"
    assert len(payload[0]["findings"]) == 2
    assert payload[0]["definition"]["definition_id"] == "fake-definition"
    board.close()


def test_discover_finding_runs(tmp_path: Path) -> None:
    board = make_run(tmp_path)

    assert discover_finding_runs(tmp_path) == [tmp_path]
    board.close()
