from __future__ import annotations

import json
from pathlib import Path

import pytest

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import EvidenceRef, Finding
from spirit_study.contracts.llm import LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.pipeline.fake import FakeLLM
from spirit_study.pipeline.prepare import default_spec
from spirit_study.pipeline.prompts import PromptRegistry
from spirit_study.pipeline.stages import StageOps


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


class FlakyAnalystLLM(FakeLLM):
    """Return invalid JSON on the first analyst call only."""

    def __init__(self) -> None:
        self.analyst_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Fail the first analyst reply, then return canned valid output."""
        if request.task == "analyst":
            self.analyst_calls += 1
            if self.analyst_calls == 1:
                response = super().complete(request)
                return LLMResponse(
                    text="not json",
                    usage=response.usage,
                    model_profile=response.model_profile,
                )
        return super().complete(request)


def make_finding() -> Finding:
    """Build one finding with a valid occurrence citation."""
    return Finding(
        finding_id="pack-001-f01",
        analyst="analyst-pack-001",
        claim="The pack contains one focus occurrence.",
        evidence=[EvidenceRef(kind="occurrence", ref="occ-1")],
        confidence="high",
        method="llm-interpretation",
    )


def make_definition() -> Definition:
    """Build one definition with a valid finding citation."""
    return Definition(
        definition_id="fake-definition",
        sense_label="test",
        statement="A test definition.",
        scope="all",
        supporting_findings=["pack-001-f01"],
        supporting_occurrences=["occ-1"],
        confidence=0.5,
    )


class BadCitationSynthesisLLM(FakeLLM):
    """Cite an invented finding on the first synthesis call only."""

    def __init__(self) -> None:
        self.synthesis_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return an invalid definition first, then canned valid output."""
        if request.task == "synthesis":
            self.synthesis_calls += 1
            if self.synthesis_calls == 1:
                response = super().complete(request)
                payload = json.loads(response.text)
                payload["supporting_findings"] = ["invented-finding"]
                return LLMResponse(
                    text=json.dumps(payload),
                    usage=response.usage,
                    model_profile=response.model_profile,
                )
        return super().complete(request)


class NormalisableCitationSynthesisLLM(FakeLLM):
    """Drop a hyphen from the finding ID without inventing a new one."""

    def __init__(self) -> None:
        self.synthesis_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return a definition with a punctuation-only ID difference."""
        if request.task == "synthesis":
            self.synthesis_calls += 1
            response = super().complete(request)
            payload = json.loads(response.text)
            payload["supporting_findings"] = ["pack001f01"]
            return LLMResponse(
                text=json.dumps(payload),
                usage=response.usage,
                model_profile=response.model_profile,
            )
        return super().complete(request)


class BadAnalystEvidenceLLM(FakeLLM):
    """Cite an invented occurrence on the first analyst call only."""

    def __init__(self) -> None:
        self.analyst_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return invalid evidence first, then canned valid output."""
        if request.task == "analyst":
            self.analyst_calls += 1
            if self.analyst_calls == 1:
                response = super().complete(request)
                payload = json.loads(response.text)
                payload["findings"][0]["evidence"] = [
                    {"kind": "occurrence", "ref": "invented-occ"}
                ]
                return LLMResponse(
                    text=json.dumps(payload),
                    usage=response.usage,
                    model_profile=response.model_profile,
                )
        return super().complete(request)


class BadOccurrenceSynthesisLLM(FakeLLM):
    """Cite an invented supporting occurrence on the first synthesis call."""

    def __init__(self) -> None:
        self.synthesis_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return an invalid occurrence first, then canned valid output."""
        if request.task == "synthesis":
            self.synthesis_calls += 1
            if self.synthesis_calls == 1:
                response = super().complete(request)
                payload = json.loads(response.text)
                payload["supporting_occurrences"] = ["invented-occ"]
                return LLMResponse(
                    text=json.dumps(payload),
                    usage=response.usage,
                    model_profile=response.model_profile,
                )
        return super().complete(request)


class BadTargetVerificationLLM(FakeLLM):
    """Use a wrong definition target on the first verification call only."""

    def __init__(self) -> None:
        self.verification_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return a bad target first, then canned valid output."""
        if request.task == "verification":
            self.verification_calls += 1
            if self.verification_calls == 1:
                response = super().complete(request)
                payload = json.loads(response.text)
                payload["checks"][0]["target_kind"] = "definition"
                payload["checks"][0]["target_id"] = "wrong-definition"
                return LLMResponse(
                    text=json.dumps(payload),
                    usage=response.usage,
                    model_profile=response.model_profile,
                )
        return super().complete(request)


class HopelessAnalystLLM(FakeLLM):
    """Return invalid JSON on every analyst call."""

    def __init__(self) -> None:
        self.analyst_calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return invalid JSON for analysts and canned output otherwise."""
        if request.task == "analyst":
            self.analyst_calls += 1
            response = super().complete(request)
            return LLMResponse(
                text="not json",
                usage=response.usage,
                model_profile=response.model_profile,
            )
        return super().complete(request)


def test_invalid_json_is_repaired_once(tmp_path: Path) -> None:
    llm = FlakyAnalystLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    findings = ops.analyse(make_pack())

    assert len(findings) == 1
    assert llm.analyst_calls == 2
    assert ops.usage_for("analyst").calls == 2
    board.close()


def test_invented_finding_is_repaired(tmp_path: Path) -> None:
    llm = BadCitationSynthesisLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    definition = ops.synthesise([make_finding()])

    assert definition.supporting_findings == ["pack-001-f01"]
    assert llm.synthesis_calls == 2
    assert ops.usage_for("synthesis").calls == 2
    board.close()


def test_invalid_analyst_evidence_is_repaired(tmp_path: Path) -> None:
    llm = BadAnalystEvidenceLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    findings = ops.analyse(make_pack())

    assert findings[0].evidence[0].ref == "occ-1"
    assert llm.analyst_calls == 2
    assert ops.usage_for("analyst").calls == 2
    board.close()


def test_invented_supporting_occurrence_is_repaired(
    tmp_path: Path,
) -> None:
    llm = BadOccurrenceSynthesisLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    definition = ops.synthesise([make_finding()])

    assert definition.supporting_occurrences == ["occ-1"]
    assert llm.synthesis_calls == 2
    assert ops.usage_for("synthesis").calls == 2
    board.close()


def test_hyphenation_slip_is_resolved_without_a_repair(
    tmp_path: Path,
) -> None:
    llm = NormalisableCitationSynthesisLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    definition = ops.synthesise([make_finding()])

    assert definition.supporting_findings == ["pack-001-f01"]
    assert llm.synthesis_calls == 1
    assert ops.usage_for("synthesis").calls == 1
    board.close()


def test_wrong_verification_target_is_repaired(tmp_path: Path) -> None:
    llm = BadTargetVerificationLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    verification = ops.verify(make_definition(), [make_finding()], 1)

    assert llm.verification_calls == 2
    assert ops.usage_for("verification").calls == 2
    assert any(
        check.target_kind == "definition"
        and check.target_id == "fake-definition"
        for check in verification.checks
    )
    board.close()


def test_second_invalid_json_is_raised(tmp_path: Path) -> None:
    llm = HopelessAnalystLLM()
    board = Blackboard(tmp_path / "bb.sqlite", run_id="run-1")
    ops = StageOps(
        "run-1",
        default_spec(approved=True),
        PromptRegistry(),
        llm,
        board,
    )

    with pytest.raises(ValueError, match="did not return JSON"):
        ops.analyse(make_pack())

    assert llm.analyst_calls == 2
    assert ops.usage_for("analyst").calls == 2
    board.close()
