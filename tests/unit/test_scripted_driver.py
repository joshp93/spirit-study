from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path

import pytest

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.scripted_driver import ScriptedDriver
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
) -> DriverContext:
    """Build a driver context around one LLM stand-in."""
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=default_spec(approved=True),
        blackboard_path=board.path,
        packs=packs,
        prompts=PromptRegistry(),
        llm=llm,
        blackboard=board,
    )


class SlowFakeLLM(FakeLLM):
    """A fake LLM that records concurrency."""

    def __init__(self, delay: float = 0.03):
        self.delay = delay
        self._lock = threading.Lock()
        self.in_flight = 0
        self.max_in_flight = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Sleep briefly while tracking how many calls are in flight."""
        with self._lock:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            time.sleep(self.delay)
            return super().complete(request)
        finally:
            with self._lock:
                self.in_flight -= 1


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


def test_scripted_driver_limits_concurrent_analysts(tmp_path: Path) -> None:
    llm = SlowFakeLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    packs = [
        make_pack(f"pack-{index:03d}", f"occ-{index}")
        for index in range(1, 5)
    ]

    result = asyncio.run(
        ScriptedDriver(max_concurrency=2).run(
            make_context(tmp_path, board, packs, llm)
        )
    )

    assert llm.max_in_flight == 2
    assert len(result.definitions) == 1
    assert board.count(kind="finding") == 4
    board.close()


def test_scripted_driver_revises_after_blocking_issues(
    tmp_path: Path,
) -> None:
    llm = CriticalVerifierLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")

    result = asyncio.run(
        ScriptedDriver(max_rounds=2).run(
            make_context(
                tmp_path, board, [make_pack("pack-001", "occ-1")], llm
            )
        )
    )

    assert llm.verification_rounds == [1, 2]
    assert len(result.verification_rounds) == 2
    assert len(llm.synthesis_prompts) == 2
    assert "Previous verification blocking issues" in llm.synthesis_prompts[-1]
    assert result.unresolved_disputes == []
    board.close()


def test_scripted_driver_stops_at_the_round_limit(tmp_path: Path) -> None:
    llm = AlwaysBlockingLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")

    result = asyncio.run(
        ScriptedDriver(max_rounds=2).run(
            make_context(
                tmp_path, board, [make_pack("pack-001", "occ-1")], llm
            )
        )
    )

    assert len(result.verification_rounds) == 2
    assert result.unresolved_disputes == ["Still wrong."]
    board.close()


@pytest.mark.parametrize(
    ("max_concurrency", "max_rounds"),
    [(0, 1), (1, 0)],
)
def test_scripted_driver_rejects_invalid_limits(
    max_concurrency: int, max_rounds: int
) -> None:
    with pytest.raises(ValueError):
        ScriptedDriver(
            max_concurrency=max_concurrency, max_rounds=max_rounds
        )
