"""JSON payload shapes exchanged across the Temporal workflow boundary."""

from __future__ import annotations

from typing import Any, TypedDict

ANALYSE_PACK = "analyse_pack"
SYNTHESISE = "synthesise"
VERIFY = "verify"
AWAIT_CONSULTATIONS = "await_consultations"

STAGE_NAMES = ("analyst", "synthesis", "verification")


class RunConfig(TypedDict):
    """Location and identity inputs shared by every activity."""

    run_id: str
    spec: dict[str, Any]
    prompts_dir: str
    blackboard_path: str
    run_dir: str


class UsagePayload(TypedDict):
    """A JSON-safe usage record accumulated by the workflow."""

    calls: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float


class AnalysePackRequest(TypedDict):
    """Input for one analyst activity."""

    config: RunConfig
    pack_id: str


class AnalysePackResult(TypedDict):
    """Findings and usage produced for one pack."""

    findings: list[dict[str, Any]]
    usage: UsagePayload


class SynthesiseRequest(TypedDict):
    """Input for one synthesis activity."""

    config: RunConfig
    findings: list[dict[str, Any]]
    feedback: str | None
    revision: int


class SynthesiseResult(TypedDict):
    """Definition and usage produced by one synthesis call."""

    definition: dict[str, Any]
    usage: UsagePayload


class VerifyRequest(TypedDict):
    """Input for one verification activity."""

    config: RunConfig
    definition: dict[str, Any]
    findings: list[dict[str, Any]]
    round_number: int


class VerifyResult(TypedDict):
    """Verdict and usage produced by one verification call."""

    verification: dict[str, Any]
    usage: UsagePayload


class AwaitConsultationsRequest(TypedDict):
    """Input for the consultation wait activity."""

    config: RunConfig
    deadline_seconds: float


class AwaitConsultationsResult(TypedDict):
    """Questions that were still unresolved at the deadline."""

    unresolved: list[str]


class StageBounds(TypedDict):
    """Workflow-clock bounds for the three stages."""

    analyst_started_at: str
    analyst_finished_at: str
    synthesis_started_at: str
    synthesis_finished_at: str
    verification_started_at: str
    verification_finished_at: str


class StudyWorkflowRequest(TypedDict):
    """Everything a study workflow needs to execute one run."""

    config: RunConfig
    pack_ids: list[str]
    max_rounds: int
    consult_deadline_seconds: float


class StudyWorkflowResult(TypedDict):
    """The deterministic research content and accounting from one run."""

    findings: list[dict[str, Any]]
    definition: dict[str, Any]
    verification_rounds: list[dict[str, Any]]
    unresolved: list[str]
    usage: dict[str, UsagePayload]
    bounds: StageBounds
