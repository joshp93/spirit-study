from __future__ import annotations

import asyncio
import json
import socket
from pathlib import Path

import pytest

pytest.importorskip(
    "crewai",
    reason=(
        "CrewAI requires Python <3.14; run with "
        "UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13"
    ),
)

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.crewai_driver import CrewAIDriver
from spirit_study.drivers.fake import FakeDriver
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def _offline_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the test if anything opens an external network connection."""
    real_connect = socket.socket.connect
    real_create_connection = socket.create_connection

    def is_loopback(address: object) -> bool:
        host = address[0] if isinstance(address, tuple) else address
        return host in LOOPBACK_HOSTS

    def guarded_connect(sock: socket.socket, address: object) -> None:
        if not is_loopback(address):
            raise AssertionError("network access is not allowed in this test")
        real_connect(sock, address)

    def guarded_create_connection(
        address: object, *args: object, **kwargs: object
    ) -> socket.socket:
        if not is_loopback(address):
            raise AssertionError("network access is not allowed in this test")
        return real_create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create_connection)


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
    spec: LexemeSpec,
    llm: FakeLLM | None = None,
) -> DriverContext:
    """Build a driver context around one LLM stand-in."""
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=spec,
        blackboard_path=board.path,
        packs=packs,
        prompts=PromptRegistry(),
        llm=llm or FakeLLM(),
        blackboard=board,
    )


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


def run_driver(
    driver: CrewAIDriver | FakeDriver,
    tmp_path: Path,
    board: Blackboard,
    packs: list[Pack],
    spec: LexemeSpec,
    llm: FakeLLM | None = None,
):
    """Run one driver to completion on its own blackboard."""
    return asyncio.run(driver.run(make_context(tmp_path, board, packs, spec, llm)))


def test_crewai_driver_matches_the_fake_driver(tmp_path: Path) -> None:
    spec = default_spec(approved=True)
    packs = [make_pack("pack-001", "occ-1")]

    fake_board = Blackboard(tmp_path / "fake.sqlite", run_id="run-1")
    fake_result = run_driver(FakeDriver(), tmp_path, fake_board, packs, spec)
    fake_board.close()

    crew_board = Blackboard(tmp_path / "crewai.sqlite", run_id="run-1")
    crew_result = run_driver(CrewAIDriver(), tmp_path, crew_board, packs, spec)
    crew_board.close()

    exclusions = {"driver", "stages"}
    assert crew_result.driver == "crewai"
    assert crew_result.model_dump(mode="json", exclude=exclusions) == fake_result.model_dump(
        mode="json", exclude=exclusions
    )


def test_crewai_driver_records_one_finding_per_pack_and_one_decision_each(
    tmp_path: Path,
) -> None:
    board = Blackboard(tmp_path / "crewai.sqlite", run_id="run-1")
    packs = [make_pack("pack-001", "occ-1"), make_pack("pack-002", "occ-2")]

    result = run_driver(
        CrewAIDriver(),
        tmp_path,
        board,
        packs,
        default_spec(approved=True),
    )

    assert board.count(kind="finding") == len(packs)
    assert board.count(kind="decision") == 2
    assert len(result.verification_rounds) == 1
    assert result.verification_rounds[0].round == 1
    assert {entry.payload["analyst"] for entry in board.entries(kind="finding")} == {
        "fake-analyst-pack-001",
        "fake-analyst-pack-002",
    }
    board.close()


def test_crewai_driver_revises_after_blocking_issues(
    tmp_path: Path,
) -> None:
    llm = CriticalVerifierLLM()
    board = Blackboard(tmp_path / "crewai.sqlite", run_id="run-1")

    result = run_driver(
        CrewAIDriver(max_rounds=2),
        tmp_path,
        board,
        [make_pack("pack-001", "occ-1")],
        default_spec(approved=True),
        llm,
    )

    assert llm.verification_rounds == [1, 2]
    assert len(result.verification_rounds) == 2
    assert len(llm.synthesis_prompts) == 2
    assert "Previous verification blocking issues" in llm.synthesis_prompts[-1]
    assert result.unresolved_disputes == []
    board.close()


def test_crewai_driver_rejects_invalid_round_limits() -> None:
    with pytest.raises(ValueError):
        CrewAIDriver(max_rounds=0)
