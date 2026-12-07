from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.fake import FakeDriver
from spirit_study.drivers.openhands_driver import (
    FakeRuntime,
    McpHttpClient,
    OpenHandsDriver,
    RuntimeSession,
    SdkOpenHandsRuntime,
)
from spirit_study.drivers.openhands_driver.endpoint import McpEndpoint
from spirit_study.mcp.server import McpService
from spirit_study.pipeline.assemble import validate_result
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry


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
    llm: FakeLLM | None = None,
) -> DriverContext:
    """Build a deterministic driver context."""
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=spec or default_spec(approved=True),
        blackboard_path=board.path,
        packs=packs,
        prompts=PromptRegistry(),
        llm=llm or FakeLLM(),
        blackboard=board,
    )


def corpus_connection(*occ_ids: str) -> sqlite3.Connection:
    """Return an in-memory corpus holding the given occurrence IDs."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE token (occ_key TEXT PRIMARY KEY)")
    for occ_id in occ_ids:
        connection.execute("INSERT INTO token (occ_key) VALUES (?)", (occ_id,))
    return connection


def make_corpus_database(path: Path) -> Path:
    """Create a minimal corpus database with one focus token."""
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE token (
            id INTEGER PRIMARY KEY, corpus TEXT, strong_base TEXT,
            occ_key TEXT, book TEXT, chapter INTEGER, verse INTEGER,
            word INTEGER, ref TEXT, ref_org TEXT, surface TEXT,
            normalized TEXT, strong_disambig TEXT
        )
        """
    )
    connection.execute(
        """
        INSERT INTO token
            (id, corpus, strong_base, occ_key, book, chapter, verse, word,
             ref, ref_org, surface, normalized, strong_disambig)
        VALUES (1, 'greek_nt', 'G4151', 'occ-1', 'Jhn', 3, 8, 1,
                'Jhn.3.8', 'Jhn.3.8', 'πνεῦμα', 'πνευμα', 'G')
        """
    )
    connection.commit()
    connection.close()
    return path


def finding_payload(finding_id: str = "manual-1") -> dict[str, Any]:
    """Return a valid finding payload citing occurrence ``occ-1``."""
    return {
        "finding_id": finding_id,
        "analyst": "openhands-analyst",
        "claim": "The pack contains one focus occurrence.",
        "evidence": [{"kind": "occurrence", "ref": "occ-1"}],
        "confidence": "high",
        "method": "sql-count",
        "stats": {"occurrences": 1.0},
        "caveats": [],
    }


class CorpusProbeRuntime:
    """Read corpus counts, then post one finding, entirely over MCP."""

    def __init__(self) -> None:
        self.counts: object = None

    def run(self, session: Any) -> None:
        """Query the corpus and write one finding through the endpoint."""
        client = McpHttpClient(session.mcp_url)
        self.counts = client.call("corpus_counts", {})
        client.call(
            "blackboard_add",
            {
                "entry_id": "finding:manual-1",
                "kind": "finding",
                "author_agent": "openhands-analyst",
                "payload": finding_payload(),
            },
        )
        client.call(
            "blackboard_resolve",
            {"entry_id": "finding:manual-1", "payload": {}},
        )


class AlwaysBlockingLLM(FakeLLM):
    """Reject every verification round."""

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return canned output with a blocking issue on every round."""
        response = super().complete(request)
        if request.task != "verification":
            return response
        payload = json.loads(response.text)
        payload["blocking_issues"] = ["Still wrong."]
        return LLMResponse(
            text=json.dumps(payload),
            usage=response.usage,
            model_profile=response.model_profile,
        )


class MalformedRuntime:
    """Post a finding that does not satisfy the finding contract."""

    def run(self, session: Any) -> None:
        """Write an incomplete finding through the endpoint."""
        client = McpHttpClient(session.mcp_url)
        client.call(
            "blackboard_add",
            {
                "entry_id": "finding:bad",
                "kind": "finding",
                "author_agent": "openhands-analyst",
                "payload": {"claim": "missing required fields"},
            },
        )


def test_openhands_driver_matches_fake_driver(tmp_path: Path) -> None:
    packs = [make_pack("pack-001", "occ-1")]
    spec = default_spec(approved=True)

    fake_board = Blackboard(tmp_path / "fake.sqlite", run_id="run-1")
    fake_result = asyncio.run(FakeDriver().run(make_context(tmp_path, fake_board, packs, spec)))

    openhands_board = Blackboard(tmp_path / "openhands.sqlite", run_id="run-1")
    driver = OpenHandsDriver(FakeRuntime(), corpus_path=tmp_path / "corpus.sqlite")
    result = asyncio.run(driver.run(make_context(tmp_path, openhands_board, packs, spec)))

    assert result.driver == "openhands"
    assert result.model_dump(mode="json", exclude={"driver", "stages"}) == fake_result.model_dump(
        mode="json", exclude={"driver", "stages"}
    )
    assert validate_result(result, corpus_connection("occ-1"), openhands_board) == []
    assert openhands_board.count(kind="finding") == fake_board.count(kind="finding")
    assert openhands_board.count(kind="decision") == fake_board.count(kind="decision")
    fake_board.close()
    openhands_board.close()


def test_fake_runtime_posts_findings_through_mcp(tmp_path: Path) -> None:
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    driver = OpenHandsDriver(FakeRuntime(), corpus_path=tmp_path / "corpus.sqlite")

    result = asyncio.run(
        driver.run(make_context(tmp_path, board, [make_pack("pack-001", "occ-1")]))
    )

    entries = board.entries(kind="finding")
    assert len(entries) == 1
    assert entries[0].entry_id == "finding:fake-pack-001-all"
    assert entries[0].status == "resolved"
    assert entries[0].author_agent == "fake-analyst-pack-001"
    assert entries[0].model_profile == "fake"
    assert entries[0].payload["finding_id"] == "fake-pack-001-all"
    assert result.definitions[0].supporting_findings == ["fake-pack-001-all"]
    board.close()


def test_driver_exposes_the_corpus_over_mcp(tmp_path: Path) -> None:
    corpus_path = make_corpus_database(tmp_path / "corpus.sqlite")
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    runtime = CorpusProbeRuntime()
    driver = OpenHandsDriver(runtime, corpus_path=corpus_path)

    result = asyncio.run(
        driver.run(make_context(tmp_path, board, [make_pack("pack-001", "occ-1")]))
    )

    assert runtime.counts == [{"corpus": "greek_nt", "strong_base": "G4151", "occurrences": 1}]
    assert board.count(kind="finding") == 1
    assert result.definitions[0].supporting_findings == ["manual-1"]
    assert validate_result(result, corpus_connection("occ-1"), board) == []
    board.close()


def test_openhands_driver_revises_after_blocking_issues(
    tmp_path: Path,
) -> None:
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    driver = OpenHandsDriver(
        FakeRuntime(),
        corpus_path=tmp_path / "corpus.sqlite",
        max_rounds=2,
    )

    result = asyncio.run(
        driver.run(
            make_context(
                tmp_path,
                board,
                [make_pack("pack-001", "occ-1")],
                llm=AlwaysBlockingLLM(),
            )
        )
    )

    assert len(result.verification_rounds) == 2
    assert result.unresolved_disputes == ["Still wrong."]
    board.close()


def test_endpoint_advertises_a_public_host(tmp_path: Path) -> None:
    corpus_path = make_corpus_database(tmp_path / "corpus.sqlite")
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    endpoint = McpEndpoint(
        McpService(corpus_path, board),
        "127.0.0.1",
        0,
        public_host="host.docker.internal",
    )

    with endpoint as url:
        assert url.startswith("http://host.docker.internal:")
        assert url.endswith("/mcp")

    board.close()


def test_sdk_runtime_task_is_bounded_and_cites_samples() -> None:
    session = RuntimeSession(
        run_id="run-1",
        mcp_url="http://host.docker.internal:1234/mcp",
        packs=[make_pack("pack-001", "occ-1")],
        analysis_ops=None,  # type: ignore[arg-type]
    )

    task = SdkOpenHandsRuntime().task(session)

    assert "Do not call corpus_counts" in task
    assert "blackboard_add" in task
    assert "occ-1" in task
    assert "pack-001" in task
    assert "one finding per pack" in task


def test_driver_rejects_malformed_finding_payload(tmp_path: Path) -> None:
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    driver = OpenHandsDriver(MalformedRuntime(), corpus_path=tmp_path / "corpus.sqlite")

    with pytest.raises(ValidationError):
        asyncio.run(driver.run(make_context(tmp_path, board, [make_pack("pack-001", "occ-1")])))

    assert board.count(kind="finding") == 1
    board.close()
