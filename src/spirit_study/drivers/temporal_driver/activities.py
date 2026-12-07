"""Activities that run the shared stage operations for the Temporal driver."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

from temporalio import activity

from spirit_study.blackboard.store import Blackboard
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.lexeme import LexemeSpec
from spirit_study.contracts.llm import LLMClient
from spirit_study.contracts.result import Usage
from spirit_study.contracts.run import Pack
from spirit_study.drivers.temporal_driver.messages import (
    ANALYSE_PACK,
    AWAIT_CONSULTATIONS,
    SYNTHESISE,
    VERIFY,
    AnalysePackRequest,
    AnalysePackResult,
    AwaitConsultationsRequest,
    AwaitConsultationsResult,
    RunConfig,
    SynthesiseRequest,
    SynthesiseResult,
    UsagePayload,
    VerifyRequest,
    VerifyResult,
)
from spirit_study.pipeline.prompts import PromptRegistry
from spirit_study.pipeline.stages import StageOps

LLMFactory = Callable[[], LLMClient]


def default_llm_factory() -> LLMClient:
    """Return the live OpenAI-compatible model client."""
    from spirit_study.llm.openai_compat import OpenAICompatibleClient

    return OpenAICompatibleClient()


def _open_blackboard(config: RunConfig) -> Blackboard:
    """Open a dedicated blackboard connection for one activity."""
    return Blackboard(config["blackboard_path"], run_id=config["run_id"])


@lru_cache(maxsize=4)
def _load_packs(run_dir: str) -> tuple[Pack, ...]:
    """Load the frozen packs for one run directory."""
    data = json.loads(
        (Path(run_dir) / "packs.json").read_text(encoding="utf-8")
    )
    return tuple(Pack.model_validate(item) for item in data)


def _pack_for(config: RunConfig, pack_id: str) -> Pack:
    """Return one frozen pack by ID."""
    for pack in _load_packs(config["run_dir"]):
        if pack.pack_id == pack_id:
            return pack
    raise KeyError(f"pack {pack_id!r} not found in {config['run_dir']}")


def _stage_ops(config: RunConfig, blackboard: Blackboard, llm: LLMClient) -> StageOps:
    """Rebuild the shared stage operations from serialised run inputs."""
    return StageOps(
        run_id=config["run_id"],
        spec=LexemeSpec.model_validate(config["spec"]),
        prompts=PromptRegistry(Path(config["prompts_dir"])),
        llm=llm,
        blackboard=blackboard,
    )


def _usage_payload(usage: Usage) -> UsagePayload:
    """Convert a usage contract into its JSON payload."""
    return cast(UsagePayload, usage.model_dump(mode="json"))


def _finding_payloads(findings: list[Finding]) -> list[dict[str, Any]]:
    """Convert findings into JSON payloads."""
    return [finding.model_dump(mode="json") for finding in findings]


def _run_analysis(
    config: RunConfig, pack_id: str, llm: LLMClient
) -> AnalysePackResult:
    """Analyse one frozen pack against a fresh blackboard connection."""
    with _open_blackboard(config) as blackboard:
        ops = _stage_ops(config, blackboard, llm)
        findings = ops.analyse(_pack_for(config, pack_id))
        return AnalysePackResult(
            findings=_finding_payloads(findings),
            usage=_usage_payload(ops.usage),
        )


def _run_synthesis(
    config: RunConfig, request: SynthesiseRequest, llm: LLMClient
) -> SynthesiseResult:
    """Synthesise a definition against a fresh blackboard connection."""
    findings = [Finding.model_validate(item) for item in request["findings"]]
    with _open_blackboard(config) as blackboard:
        ops = _stage_ops(config, blackboard, llm)
        definition = ops.synthesise(findings, request["feedback"], request["revision"])
        return SynthesiseResult(
            definition=definition.model_dump(mode="json"),
            usage=_usage_payload(ops.usage),
        )


def _run_verification(config: RunConfig, request: VerifyRequest, llm: LLMClient) -> VerifyResult:
    """Verify a definition against a fresh blackboard connection."""
    definition = Definition.model_validate(request["definition"])
    findings = [Finding.model_validate(item) for item in request["findings"]]
    with _open_blackboard(config) as blackboard:
        ops = _stage_ops(config, blackboard, llm)
        verification = ops.verify(definition, findings, request["round_number"])
        return VerifyResult(
            verification=verification.model_dump(mode="json"),
            usage=_usage_payload(ops.usage),
        )


def _run_consultation_wait(
    config: RunConfig,
    request: AwaitConsultationsRequest,
    llm: LLMClient,
) -> AwaitConsultationsResult:
    """Wait for consultations against a fresh blackboard connection."""
    with _open_blackboard(config) as blackboard:
        ops = _stage_ops(config, blackboard, llm)
        unresolved = ops.wait_for_consultations(request["deadline_seconds"])
        return AwaitConsultationsResult(unresolved=unresolved)


def create_activities(llm_factory: LLMFactory) -> list[Callable[..., Any]]:
    """Build activity callables bound to one model client.

    Args:
        llm_factory: Creates the client used by every activity in this worker.

    Returns:
        The activity callables to register on a worker.
    """
    llm = llm_factory()

    @activity.defn(name=ANALYSE_PACK)
    async def analyse_pack(
        request: AnalysePackRequest,
    ) -> AnalysePackResult:
        """Analyse one pack and return its findings and usage."""
        return await asyncio.to_thread(
            _run_analysis, request["config"], request["pack_id"], llm
        )

    @activity.defn(name=SYNTHESISE)
    async def synthesise(request: SynthesiseRequest) -> SynthesiseResult:
        """Synthesise a definition from findings and return it with usage."""
        return await asyncio.to_thread(_run_synthesis, request["config"], request, llm)

    @activity.defn(name=VERIFY)
    async def verify(request: VerifyRequest) -> VerifyResult:
        """Verify a definition and return the verdict with usage."""
        return await asyncio.to_thread(_run_verification, request["config"], request, llm)

    @activity.defn(name=AWAIT_CONSULTATIONS)
    async def await_consultations(
        request: AwaitConsultationsRequest,
    ) -> AwaitConsultationsResult:
        """Wait for consultations and return still-unresolved questions."""
        return await asyncio.to_thread(_run_consultation_wait, request["config"], request, llm)

    return [analyse_pack, synthesise, verify, await_consultations]
