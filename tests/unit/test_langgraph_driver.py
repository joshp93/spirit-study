from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
from pathlib import Path

import pytest

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.fake import FakeDriver
from spirit_study.drivers.langgraph_driver import LangGraphDriver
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
    llm: FakeLLM,
    spec: LexemeSpec | None = None,
) -> DriverContext:
    """Build a driver context around one LLM stand-in."""
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=spec or default_spec(approved=True),
        blackboard_path=board.path,
        packs=packs,
        prompts=PromptRegistry(),
        llm=llm,
        blackboard=board,
    )


def corpus_connection() -> sqlite3.Connection:
    """Return an in-memory corpus with both cited occurrences."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE token (occ_key TEXT PRIMARY KEY)")
    connection.execute("INSERT INTO token (occ_key) VALUES ('occ-1')")
    connection.execute("INSERT INTO token (occ_key) VALUES ('occ-2')")
    return connection


class CountingFakeLLM(FakeLLM):
    """A fake LLM that counts calls by task."""

    def __init__(self):
        self.counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Count one call, then delegate to the canned response."""
        with self._lock:
            self.counts[request.task] = self.counts.get(request.task, 0) + 1
        return super().complete(request)


class CriticalVerifierLLM(FakeLLM):
    """Reject the first verification round and record synthesis prompts."""

    def __init__(self):
        self.verification_rounds: list[int] = []
        self.synthesis_prompts: list[str] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return canned output, adding a blocking issue to round one."""
        if request.task == "synthesis":
            self.synthesis_prompts.append(request.messages[0].content)
        response = super().complete(request)
        if request.task != "verification":
            return response
        round_number = int(request.metadata["round"])
        self.verification_rounds.append(round_number)
        if round_number != 1:
            return response
        payload = json.loads(response.text)
        payload["blocking_issues"] = ["The definition cites no occurrence."]
        return LLMResponse(
            text=json.dumps(payload),
            usage=response.usage,
            model_profile=response.model_profile,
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


def test_langgraph_driver_matches_fake_research_content(
    tmp_path: Path,
) -> None:
    packs = [make_pack("pack-001", "occ-1"), make_pack("pack-002", "occ-2")]
    spec = default_spec(approved=True)
    fake_board = Blackboard(tmp_path / "fake.sqlite", run_id="run-1")
    graph_board = Blackboard(tmp_path / "langgraph.sqlite", run_id="run-1")

    fake_result = asyncio.run(
        FakeDriver().run(make_context(tmp_path, fake_board, packs, FakeLLM(), spec))
    )
    graph_result = asyncio.run(
        LangGraphDriver().run(make_context(tmp_path, graph_board, packs, FakeLLM(), spec))
    )

    assert graph_result.driver == "langgraph"
    assert validate_result(graph_result, corpus_connection(), graph_board) == []
    assert graph_result.model_dump(
        mode="json", exclude={"driver", "stages"}
    ) == fake_result.model_dump(mode="json", exclude={"driver", "stages"})
    assert graph_board.count(kind="finding") == len(packs)
    assert graph_board.count(kind="finding") == fake_board.count(kind="finding")
    fake_board.close()
    graph_board.close()


def test_langgraph_driver_fans_out_one_finding_per_pack(
    tmp_path: Path,
) -> None:
    llm = CountingFakeLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    packs = [make_pack(f"pack-{index:03d}", f"occ-{index}") for index in range(1, 5)]

    result = asyncio.run(LangGraphDriver().run(make_context(tmp_path, board, packs, llm)))

    finding_ids = {entry.payload["finding_id"] for entry in board.entries(kind="finding")}
    assert finding_ids == {f"fake-pack-{index:03d}-all" for index in range(1, 5)}
    assert llm.counts.get("analyst") == len(packs)
    assert len(result.definitions) == 1
    board.close()


def test_langgraph_driver_resumes_without_repeating_completed_calls(
    tmp_path: Path,
) -> None:
    llm = CountingFakeLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    packs = [make_pack("pack-001", "occ-1"), make_pack("pack-002", "occ-2")]
    ctx = make_context(tmp_path, board, packs, llm)
    driver = LangGraphDriver()

    first = asyncio.run(driver.run(ctx))
    counts_after_first = dict(llm.counts)
    findings_after_first = board.count(kind="finding")
    second = asyncio.run(driver.run(ctx))

    assert dict(llm.counts) == counts_after_first
    assert board.count(kind="finding") == findings_after_first
    assert second.model_dump(mode="json") == first.model_dump(mode="json")
    board.close()


def test_langgraph_driver_revises_after_blocking_issues(
    tmp_path: Path,
) -> None:
    llm = CriticalVerifierLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")

    result = asyncio.run(
        LangGraphDriver(max_rounds=2).run(
            make_context(
                tmp_path,
                board,
                [make_pack("pack-001", "occ-1")],
                llm,
            )
        )
    )

    assert llm.verification_rounds == [1, 2]
    assert len(result.verification_rounds) == 2
    assert len(llm.synthesis_prompts) == 2
    assert "Previous verification blocking issues" in llm.synthesis_prompts[-1]
    assert result.unresolved_disputes == []
    board.close()


def test_langgraph_driver_stops_at_the_round_limit(tmp_path: Path) -> None:
    llm = AlwaysBlockingLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")

    result = asyncio.run(
        LangGraphDriver(max_rounds=2).run(
            make_context(
                tmp_path,
                board,
                [make_pack("pack-001", "occ-1")],
                llm,
            )
        )
    )

    assert len(result.verification_rounds) == 2
    assert result.unresolved_disputes == ["Still wrong."]
    board.close()


def test_langgraph_driver_rejects_invalid_round_limit() -> None:
    with pytest.raises(ValueError):
        LangGraphDriver(max_rounds=0)
