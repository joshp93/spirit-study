from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.blackboard import Question
from spirit_study.contracts.consultation import Consultation
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack, PackSummary, RunManifest
from spirit_study.drivers.fake import FakeDriver
from spirit_study.pipeline.assemble import write_result
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry
from spirit_study.report.review_page import render_page
from spirit_study.report.run_review import (
    build_run_payload,
    discover_prepared_runs,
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


def make_run(tmp_path: Path) -> Blackboard:
    """Write a complete run with a consultation and frozen packs."""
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
    )
    result = asyncio.run(FakeDriver().run(context))
    write_result(result, tmp_path / "result.json")

    question = Question(
        question_id="q-001",
        complexity="high",
        why_it_matters="Does the spirit here mean the Holy Spirit?",
    )
    question_entry = board.add(
        "question:pack-001:q-001",
        "question",
        "analyst-pack-001",
        question.model_dump(mode="json"),
        model_profile="fake",
    )
    consultation = Consultation(
        consultation_id="consultation:q-001",
        question_id="q-001",
        participants=["evidence-check", "devils-advocate"],
        model_profiles=["gemini-flash", "qwen-max"],
        transcript=[
            {"speaker": "evidence-check", "content": "The citation resolves."},
            {"speaker": "devils-advocate", "content": "Check the wider clause."},
        ],
        conclusion="Provisional answer supported.",
        confidence="medium",
        dissent=["The clause may be read differently."],
    )
    consultation_entry = board.add(
        consultation.consultation_id,
        "consultation",
        "consultation-service",
        consultation.model_dump(mode="json"),
        parent_id=question_entry.entry_id,
        model_profile="panel",
    )
    board.resolve(consultation_entry.entry_id, {})
    board.resolve(
        question_entry.entry_id,
        {"consultation_entry_id": consultation_entry.entry_id},
    )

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
                prompt_chars=100,
            )
        ],
        occurrence_count=1,
    )
    (tmp_path / "run.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    (tmp_path / "packs.json").write_text(
        json.dumps([pack.model_dump(mode="json")]), encoding="utf-8"
    )
    return board


def test_run_payload_links_findings_questions_and_consultations(
    tmp_path: Path,
) -> None:
    board = make_run(tmp_path)

    payload = build_run_payload(tmp_path)

    assert payload["packs"][0]["id"] == "pack-001"
    assert payload["findings"][0]["packs"] == ["pack-001"]
    assert payload["questions"][0]["pack"] == "pack-001"
    assert payload["questions"][0]["consultation_id"] == "consultation:q-001"
    assert payload["consultations"][0]["transcript"][0]["speaker"] == "evidence-check"
    assert payload["final_definition"]["packs"] == ["pack-001"]
    assert all(finding["cited"] for finding in payload["findings"])
    board.close()


def test_discover_prepared_runs(tmp_path: Path) -> None:
    board = make_run(tmp_path)

    assert discover_prepared_runs(tmp_path) == [tmp_path]
    board.close()


def test_render_page_contains_run_views() -> None:
    html = render_page({"generated": "now", "runs": []})

    assert 'id="view-findings"' in html
    assert "Consultation panel" in html
    assert '"runs":[]' in html
