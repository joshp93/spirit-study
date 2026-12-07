from __future__ import annotations

import asyncio
import json
from pathlib import Path

from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, Worker

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.fake import FakeDriver
from spirit_study.drivers.temporal_driver import TemporalDriver
from spirit_study.drivers.temporal_driver.activities import create_activities
from spirit_study.drivers.temporal_driver.runner import build_workflow_request
from spirit_study.drivers.temporal_driver.workflow import StudyWorkflow
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry

TEST_TASK_QUEUE = "temporal-driver-test"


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
    spec: LexemeSpec,
) -> DriverContext:
    """Build a driver context around one LLM stand-in."""
    (tmp_path / "packs.json").write_text(
        json.dumps([pack.model_dump(mode="json") for pack in packs]),
        encoding="utf-8",
    )
    return DriverContext(
        run_id="run-1",
        run_dir=tmp_path,
        spec=spec,
        blackboard_path=board.path,
        packs=packs,
        prompts=PromptRegistry(),
        llm=llm,
        blackboard=board,
    )


class RejectingVerifierLLM(FakeLLM):
    """Reject the first verification round and record each round."""

    def __init__(self) -> None:
        self.verification_rounds: list[int] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return canned output, adding a blocking issue to round one."""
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


def test_temporal_driver_matches_fake_driver(tmp_path: Path) -> None:
    packs = [make_pack("pack-001", "occ-1"), make_pack("pack-002", "occ-2")]
    spec = default_spec(approved=True)
    fake_board = Blackboard(tmp_path / "fake.sqlite", run_id="run-1")
    temporal_board = Blackboard(tmp_path / "temporal.sqlite", run_id="run-1")

    async def scenario() -> tuple[object, object]:
        fake_result = await FakeDriver().run(
            make_context(tmp_path, fake_board, packs, FakeLLM(), spec)
        )
        async with await WorkflowEnvironment.start_time_skipping() as env:
            temporal_result = await TemporalDriver(client_factory=lambda: env.client).run(
                make_context(tmp_path, temporal_board, packs, FakeLLM(), spec)
            )
        return fake_result, temporal_result

    try:
        fake_result, temporal_result = asyncio.run(scenario())
        fake_content = fake_result.model_dump(mode="json", exclude={"driver", "stages"})
        temporal_content = temporal_result.model_dump(mode="json", exclude={"driver", "stages"})
        assert temporal_content == fake_content
        assert temporal_result.driver == "temporal"
        assert temporal_board.count(kind="finding") == fake_board.count(kind="finding")
        assert temporal_board.count(kind="decision") == fake_board.count(kind="decision")
    finally:
        fake_board.close()
        temporal_board.close()


def test_workflow_produces_one_finding_per_pack(tmp_path: Path) -> None:
    packs = [
        make_pack("pack-001", "occ-1"),
        make_pack("pack-002", "occ-2"),
        make_pack("pack-003", "occ-3"),
    ]
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ctx = make_context(tmp_path, board, packs, FakeLLM(), default_spec(approved=True))
    request = build_workflow_request(ctx, max_rounds=2)

    async def scenario() -> dict[str, object]:
        async with (
            await WorkflowEnvironment.start_time_skipping() as env,
            Worker(
                env.client,
                task_queue=TEST_TASK_QUEUE,
                workflows=[StudyWorkflow],
                activities=create_activities(FakeLLM),
            ),
        ):
            handle = await env.client.start_workflow(
                StudyWorkflow.run,
                request,
                id="study-run-1",
                task_queue=TEST_TASK_QUEUE,
            )
            return await handle.result()

    try:
        output = asyncio.run(scenario())
        finding_ids = [finding["finding_id"] for finding in output["findings"]]
        assert finding_ids == [f"fake-{pack.pack_id}-all" for pack in packs]
        assert output["usage"]["analyst"]["calls"] == len(packs)
        assert output["usage"]["synthesis"]["calls"] == 1
        assert output["usage"]["verification"]["calls"] == 1
        assert output["usage"]["analyst"]["input_tokens"] > 0
        assert len(output["verification_rounds"]) == 1
        assert output["unresolved"] == []
    finally:
        board.close()


def test_workflow_revises_after_blocking_issues(tmp_path: Path) -> None:
    llm = RejectingVerifierLLM()
    board = Blackboard(tmp_path / "revise.sqlite", run_id="run-1")
    context = make_context(
        tmp_path,
        board,
        [make_pack("pack-001", "occ-1")],
        llm,
        default_spec(approved=True),
    )

    async def scenario() -> object:
        async with await WorkflowEnvironment.start_time_skipping() as env:
            driver = TemporalDriver(
                client_factory=lambda: env.client,
                llm_factory=lambda: llm,
                max_rounds=2,
            )
            return await driver.run(context)

    try:
        result = asyncio.run(scenario())
        assert llm.verification_rounds == [1, 2]
        assert len(result.verification_rounds) == 2
        assert result.unresolved_disputes == []
    finally:
        board.close()


def test_workflow_history_replays(tmp_path: Path) -> None:
    board = Blackboard(tmp_path / "replay.sqlite", run_id="run-1")
    context = make_context(
        tmp_path,
        board,
        [make_pack("pack-001", "occ-1")],
        FakeLLM(),
        default_spec(approved=True),
    )
    request = build_workflow_request(context, max_rounds=2)

    async def scenario() -> None:
        async with await WorkflowEnvironment.start_time_skipping() as env:
            async with Worker(
                env.client,
                task_queue=TEST_TASK_QUEUE,
                workflows=[StudyWorkflow],
                activities=create_activities(FakeLLM),
            ):
                handle = await env.client.start_workflow(
                    StudyWorkflow.run,
                    request,
                    id="study-replay",
                    task_queue=TEST_TASK_QUEUE,
                )
                await handle.result()
                history = await handle.fetch_history()
            replay = await Replayer(workflows=[StudyWorkflow]).replay_workflow(history)
            assert replay.replay_failure is None

    try:
        asyncio.run(scenario())
    finally:
        board.close()
