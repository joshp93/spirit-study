from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.consultation import Consultation
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.contracts.verification import ClaimCheck, Verification
from spirit_study.drivers.fake import FakeDriver
from spirit_study.pipeline.assemble import result_content_hash, validate_result
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry


def make_occurrence() -> Occurrence:
    """Return one focus occurrence."""
    return Occurrence(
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


def make_pack() -> Pack:
    """Return one pack containing one occurrence."""
    occurrence = make_occurrence()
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
    """Build a driver context for the fake run."""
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


def corpus_connection() -> sqlite3.Connection:
    """Return an in-memory corpus with the cited occurrence."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE token (occ_key TEXT PRIMARY KEY)")
    connection.execute("INSERT INTO token (occ_key) VALUES ('occ-1')")
    return connection


def test_fake_driver_produces_a_valid_result(tmp_path: Path) -> None:
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    result = asyncio.run(FakeDriver().run(make_context(tmp_path, board)))
    assert result.driver == "fake"
    assert result.occurrence_count == 1
    assert len(result.definitions) == 1
    assert len(result.verification_rounds) == 1
    assert result.usage_total.calls == 3
    assert result.usage_total.estimated_cost_usd == 0.0
    assert board.count(kind="finding") == 1
    assert board.count(kind="decision") == 2
    assert board.entries(status="open") == []
    assert validate_result(result, corpus_connection(), board) == []
    board.close()


def test_fake_run_is_deterministic(tmp_path: Path) -> None:
    first_board = Blackboard(tmp_path / "first.sqlite", run_id="run-1")
    first = asyncio.run(FakeDriver().run(make_context(tmp_path, first_board)))
    first_board.close()
    second_board = Blackboard(tmp_path / "second.sqlite", run_id="run-1")
    second = asyncio.run(FakeDriver().run(make_context(tmp_path, second_board)))
    second_board.close()
    assert result_content_hash(first) == result_content_hash(second)
    assert first.definitions == second.definitions
    assert first.verification_rounds == second.verification_rounds


def test_synthesis_cites_a_resolved_consultation(tmp_path: Path) -> None:
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    consultation = Consultation(
        consultation_id="consultation:q1",
        question_id="q1",
        participants=["gemini-flash", "deepseek-pro", "qwen-max"],
        model_profiles=["gemini-flash", "deepseek-pro", "qwen-max"],
        transcript=[],
        conclusion="A provisional answer.",
        confidence="medium",
    )
    board.add(
        consultation.consultation_id,
        "consultation",
        "consultation-service",
        consultation.model_dump(mode="json"),
    )
    board.resolve(consultation.consultation_id, {})
    result = asyncio.run(FakeDriver().run(make_context(tmp_path, board)))
    assert result.definitions[0].supporting_consultations == ["consultation:q1"]
    assert validate_result(result, corpus_connection(), board) == []
    board.close()


def test_validation_accepts_a_superseded_definition_target(
    tmp_path: Path,
) -> None:
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    result = asyncio.run(FakeDriver().run(make_context(tmp_path, board)))
    superseded = result.definitions[0].model_copy(
        update={"definition_id": "superseded-definition"}
    )
    board.add(
        "definition:superseded-definition",
        "decision",
        "synthesiser",
        superseded.model_dump(mode="json"),
    )
    earlier_round = Verification(
        round=1,
        verifier_context_id="fresh-1",
        checks=[
            ClaimCheck(
                target_kind="definition",
                target_id="superseded-definition",
                verdict="supported",
                reason="The earlier definition was supported.",
            )
        ],
        summary="Earlier round.",
    )
    combined = result.model_copy(
        update={
            "verification_rounds": [
                earlier_round,
                *result.verification_rounds,
            ]
        }
    )

    assert validate_result(combined, corpus_connection(), board) == []
    board.close()


def test_fake_llm_returns_json_for_each_task(tmp_path: Path) -> None:
    from spirit_study.contracts.llm import LLMMessage, LLMRequest

    llm = FakeLLM()
    for task in ("analyst", "synthesis", "verification"):
        response = llm.complete(
            LLMRequest(
                task=task,  # type: ignore[arg-type]
                messages=[LLMMessage(role="user", content="test")],
                metadata={"pack_id": "pack-001", "occurrence_ids": "occ-1"},
            )
        )
        assert response.text.startswith("{")
        assert response.usage.calls == 1
        assert response.model_profile == "fake"
