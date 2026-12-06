from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.registry import get_driver
from spirit_study.pipeline.assemble import validate_result
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry

IMPLEMENTED_DRIVERS = ("fake", "scripted")


def make_pack(pack_id: str, occ_id: str) -> Pack:
    """Build one pack containing one focus occurrence."""
    occurrence = Occurrence(
        occ_id=occ_id,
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
        passage_id=f"passage-{pack_id}",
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
        pack_id=pack_id,
        token_count=5,
        passages=[passage],
        occurrences=[occurrence],
    )


def make_context(
    tmp_path: Path,
    board: Blackboard,
    packs: list[Pack],
    spec: LexemeSpec | None = None,
) -> DriverContext:
    """Build a deterministic driver context."""
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=spec or default_spec(approved=True),
        blackboard_path=board.path,
        packs=packs,
        prompts=PromptRegistry(),
        llm=FakeLLM(),
        blackboard=board,
    )


def corpus_connection() -> sqlite3.Connection:
    """Return an in-memory corpus with both cited occurrences."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE token (occ_key TEXT PRIMARY KEY)")
    connection.execute("INSERT INTO token (occ_key) VALUES ('occ-1')")
    connection.execute("INSERT INTO token (occ_key) VALUES ('occ-2')")
    return connection


def test_every_implemented_driver_shares_the_same_research_content(
    tmp_path: Path,
) -> None:
    packs = [make_pack("pack-001", "occ-1"), make_pack("pack-002", "occ-2")]
    spec = default_spec(approved=True)
    contents: dict[str, object] = {}
    counts: dict[str, tuple[int, int]] = {}
    drivers: dict[str, str] = {}

    for name in IMPLEMENTED_DRIVERS:
        board = Blackboard(tmp_path / f"{name}.sqlite", run_id="run-1")
        result = asyncio.run(
            get_driver(name).run(
                make_context(tmp_path, board, packs, spec=spec)
            )
        )
        assert validate_result(result, corpus_connection(), board) == []
        contents[name] = result.model_dump(
            mode="json", exclude={"driver", "stages"}
        )
        counts[name] = (
            board.count(kind="finding"),
            board.count(kind="decision"),
        )
        drivers[name] = result.driver
        board.close()

    baseline = contents[IMPLEMENTED_DRIVERS[0]]
    for name in IMPLEMENTED_DRIVERS[1:]:
        assert contents[name] == baseline
    assert len(set(counts.values())) == 1
    assert set(drivers.values()) == set(IMPLEMENTED_DRIVERS)
