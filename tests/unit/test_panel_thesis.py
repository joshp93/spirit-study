from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.consult.final_panel import FakeFinalPanelRunner
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack, PackSummary, RunManifest
from spirit_study.drivers.fake import FakeDriver
from spirit_study.pipeline.assemble import write_result
from spirit_study.pipeline.audit import audit_run
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.panel import run_panel
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry
from spirit_study.pipeline.thesis import generate_thesis, publish_thesis
from spirit_study.report.events import EventLog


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


def make_run(tmp_path: Path, events: EventLog | None = None) -> None:
    """Write a completed fake run with frozen packs."""
    pack = make_pack()
    board = Blackboard(tmp_path / "blackboard.sqlite", run_id="run-1")
    context = DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=default_spec(approved=True),
        blackboard_path=board.path,
        packs=[pack],
        prompts=PromptRegistry(),
        llm=FakeLLM(),
        blackboard=board,
        events=events,
    )
    result = asyncio.run(FakeDriver().run(context))
    write_result(result, tmp_path / "result.json")
    manifest = RunManifest(
        run_id="run-1",
        created_at=datetime.now(UTC),
        spec=default_spec(approved=True),
        spec_hash="spec-hash",
        packs_hash="packs-hash",
        packs=[
            PackSummary(
                pack_id=pack.pack_id,
                token_count=pack.token_count,
                passage_count=1,
                occurrence_count=1,
            )
        ],
        occurrence_count=1,
    )
    (tmp_path / "run.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    (tmp_path / "packs.json").write_text(
        json.dumps([pack.model_dump(mode="json")]), encoding="utf-8"
    )
    board.close()


def make_connection() -> sqlite3.Connection:
    """Create an in-memory corpus table with the fake occurrence."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE token (occ_key TEXT PRIMARY KEY)")
    connection.execute("INSERT INTO token (occ_key) VALUES ('occ-1')")
    return connection


def test_panel_thesis_and_audit(tmp_path: Path) -> None:
    make_run(tmp_path)

    review = run_panel(tmp_path, FakeFinalPanelRunner())
    assert review.definition_id == "fake-definition"
    assert review.verdict == "accept_with_concerns"

    record = generate_thesis(tmp_path, FakeLLM())
    assert record.thesis.claims
    assert any(support.kind == "definition" for support in record.thesis.claims[0].support)

    connection = make_connection()
    report = audit_run(tmp_path, connection)
    connection.close()
    assert report.valid, report.errors


def test_audit_rejects_an_unknown_thesis_reference(tmp_path: Path) -> None:
    make_run(tmp_path)
    generate_thesis(tmp_path, FakeLLM())
    path = tmp_path / "thesis.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["thesis"]["claims"][0]["support"][0]["ref"] = "missing-finding"
    path.write_text(json.dumps(payload), encoding="utf-8")

    connection = make_connection()
    report = audit_run(tmp_path, connection)
    connection.close()

    assert not report.valid
    assert any("unknown finding" in error for error in report.errors)


def test_run_events_are_written(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "events.jsonl", echo=False)
    make_run(tmp_path, events=log)
    log.close()

    events = [
        json.loads(line)
        for line in (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    kinds = {event["kind"] for event in events}
    assert {
        "pack_start",
        "call_start",
        "call_end",
        "finding",
        "definition",
        "verification",
    } <= kinds


def test_publish_thesis_copies_the_snapshot(tmp_path: Path) -> None:
    make_run(tmp_path)
    generate_thesis(tmp_path, FakeLLM())

    destination = publish_thesis(tmp_path, root=tmp_path / "theses")

    assert destination == tmp_path / "theses" / tmp_path.name
    assert (destination / "thesis.md").exists()
    assert (destination / "thesis.json").exists()
