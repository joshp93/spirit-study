"""OpenHands runtimes: the injectable boundary that drives the agent.

The driver owns the MCP endpoint and the run's blackboard. A runtime owns the
agent: it reads corpus data and writes findings through that endpoint. The
live runtime starts an OpenHands agent-server container through the SDK; the
fake runtime runs in-process.
"""

from __future__ import annotations

import json
import os
import platform as platform_module
import shutil
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from spirit_study.config.env import load_settings
from spirit_study.config.registry import load_profiles, load_roles, resolve
from spirit_study.contracts.result import Usage
from spirit_study.contracts.run import Pack
from spirit_study.llm.model_id import strip_model_markers
from spirit_study.pipeline.stages import StageOps

DEFAULT_IMAGE = "ghcr.io/openhands/agent-server:1.66.0-python"
DEFAULT_TIMEOUT_SECONDS = 900.0
DEFAULT_MAX_ITERATIONS = 12
DEFAULT_MAX_OUTPUT_TOKENS = 32000
DOCKER_BIN_DIR = Path(r"C:\Program Files\Docker\Docker\resources\bin")

DEFAULT_TASK = (
    "You are the analyst for spirit-study run {run_id}.\n"
    "Your only data boundary is the MCP server at {mcp_url}.\n"
    "For each pack below, write exactly one finding with blackboard_add, then "
    "call blackboard_resolve for it.\n"
    "Do not call corpus_counts, search_occurrences, get_coverage, or "
    "get_readings; the sample context is already provided. Call get_passage "
    "only if the sample text is insufficient.\n\n"
    "Finding payload shape:\n"
    "{{\"finding_id\": \"oh-<pack_id>-01\", \"analyst\": \"openhands-analyst\", "
    "\"claim\": \"one concrete observation from the sample\", "
    "\"evidence\": [{{\"kind\": \"occurrence\", \"ref\": \"<the occurrence ID "
    "from the sample>\"}}], \"confidence\": \"high|medium|low\", "
    "\"method\": \"llm-interpretation\", "
    "\"stats\": {{\"sample_occurrences\": 1}}, "
    "\"caveats\": [\"OpenHands sample context\"]}}\n"
    "Use kind 'finding' and entry_id 'finding:<finding_id>'. The evidence ref "
    "must be the exact occurrence ID shown for that pack. Stop after one "
    "finding per pack.\n\n"
    "Pack samples:\n{pack_samples}"
)


def _pack_samples(packs: list[Pack]) -> str:
    """Render one bounded sample per pack for the agent task."""
    lines: list[str] = []
    for pack in sorted(packs, key=lambda item: item.pack_id):
        if not pack.occurrences:
            continue
        occurrence = pack.occurrences[0]
        passage = next(
            (
                item
                for item in pack.passages
                if occurrence.occ_id in item.occurrence_ids
            ),
            None,
        )
        text = passage.text if passage is not None else ""
        if len(text) > 600:
            text = f"{text[:600]}…"
        lines.append(
            f"Pack {pack.pack_id}:\n"
            f"  occurrence: {occurrence.occ_id} | ref {occurrence.ref_eng} | "
            f"surface {occurrence.surface} | gloss {occurrence.gloss}\n"
            f"  passage: {passage.passage_id if passage else 'n/a'} | {text}"
        )
    return "\n".join(lines)


class McpHttpClient:
    """A synchronous JSON-RPC client for a spirit-study MCP endpoint."""

    def __init__(self, url: str, timeout_seconds: float = 60.0):
        self.url = url
        self.timeout_seconds = timeout_seconds
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({})
        )

    def call(self, name: str, arguments: dict[str, Any]) -> object:
        """Invoke one MCP tool and return its decoded result.

        Args:
            name: The tool name from ``tools/list``.
            arguments: The tool arguments.

        Returns:
            The decoded JSON value returned by the tool.

        Raises:
            RuntimeError: The endpoint is unreachable or the tool failed.
        """
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        http_request = urllib.request.Request(
            self.url,
            data=json.dumps(request).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(
                http_request, timeout=self.timeout_seconds
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"MCP request to {self.url} failed: {exc}"
            ) from exc
        if "error" in payload:
            raise RuntimeError(f"MCP error: {payload['error']}")
        result = payload["result"]
        if result.get("isError"):
            raise RuntimeError(
                f"MCP tool {name} failed: {result['content'][0]['text']}"
            )
        return json.loads(result["content"][0]["text"])


@dataclass(frozen=True)
class RuntimeSession:
    """Everything a runtime needs to drive one run.

    Attributes:
        run_id: The prepared run identifier.
        mcp_url: The JSON-RPC URL for the run's corpus and blackboard.
        packs: The frozen packs the agent should analyse.
        analysis_ops: Private stage operations the fake runtime uses to derive
            findings without touching the run's blackboard.
    """

    run_id: str
    mcp_url: str
    packs: list[Pack]
    analysis_ops: StageOps


class OpenHandsRuntime(Protocol):
    """Drives an agent that reads corpus data and posts findings over MCP."""

    def run(self, session: RuntimeSession) -> None:
        """Run the agent against one session.

        Implementations may be synchronous or return an awaitable.
        """
        ...


def _model_profile(ops: StageOps) -> str | None:
    """Return the profile recorded for analyst calls, when available."""
    return getattr(ops.llm, "model_profile", None)


def _analyst_profile() -> str:
    """Return the configured analyst profile name."""
    role = load_roles().get("analyst", "deepseek-flash")
    return role if isinstance(role, str) else "deepseek-flash"


def _detect_platform() -> str:
    """Return the Docker platform for the agent-server image."""
    machine = platform_module.machine().lower()
    if "arm" in machine or "aarch64" in machine:
        return "linux/arm64"
    return "linux/amd64"


def _ensure_docker_path() -> None:
    """Add Docker Desktop's bin directory when it is not on PATH."""
    if shutil.which("docker"):
        return
    if DOCKER_BIN_DIR.exists():
        os.environ["PATH"] = (
            f"{DOCKER_BIN_DIR}{os.pathsep}{os.environ.get('PATH', '')}"
        )


class FakeRuntime:
    """A deterministic runtime that posts findings through the MCP endpoint.

    It derives findings with the session's private analyst operations and
    writes only over HTTP, so it exercises the same boundary a container uses.
    It makes no external network calls.
    """

    def __init__(
        self,
        client_factory: Callable[[str], McpHttpClient] = McpHttpClient,
    ):
        self._client_factory = client_factory

    def run(self, session: RuntimeSession) -> None:
        """Analyse every pack and post each finding through MCP."""
        client = self._client_factory(session.mcp_url)
        profile = _model_profile(session.analysis_ops)
        for pack in sorted(session.packs, key=lambda item: item.pack_id):
            for finding in session.analysis_ops.analyse(pack):
                entry_id = f"finding:{finding.finding_id}"
                client.call(
                    "blackboard_add",
                    {
                        "entry_id": entry_id,
                        "kind": "finding",
                        "author_agent": finding.analyst,
                        "payload": finding.model_dump(mode="json"),
                        "model_profile": profile,
                    },
                )
                client.call(
                    "blackboard_resolve",
                    {"entry_id": entry_id, "payload": {}},
                )


def _record_usage(ops: StageOps, conversation: Any) -> None:
    """Import the SDK's aggregated analyst usage into the run ledger."""
    try:
        metrics = conversation.conversation_stats.get_combined_metrics()
    except Exception:
        return
    token_usage = getattr(metrics, "accumulated_token_usage", None)
    input_tokens = int(getattr(token_usage, "prompt_tokens", 0) or 0)
    output_tokens = int(getattr(token_usage, "completion_tokens", 0) or 0)
    cost = float(getattr(metrics, "accumulated_cost", 0.0) or 0.0)
    if input_tokens or output_tokens or cost:
        ops.ledger.record(
            "analyst",
            Usage(
                calls=1,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=cost,
            ),
        )


@dataclass
class SdkOpenHandsRuntime:
    """Run the analyst in an OpenHands agent-server container via the SDK.

    The agent server runs in Docker and reaches the host MCP endpoint via
    ``host.docker.internal``. The model call itself runs in the SDK process,
    so no provider key is passed into the container.
    """

    model_profile: str | None = None
    server_image: str = DEFAULT_IMAGE
    host_port: int | None = None
    platform: str | None = None
    max_iterations: int = DEFAULT_MAX_ITERATIONS
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    reasoning_effort: str = "low"
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS

    def task(self, session: RuntimeSession) -> str:
        """Render the bounded analyst task for one session."""
        return DEFAULT_TASK.format(
            run_id=session.run_id,
            mcp_url=session.mcp_url,
            pack_samples=_pack_samples(session.packs),
        )

    def run(self, session: RuntimeSession) -> None:
        """Start the agent server, run the analyst conversation and import usage."""
        from openhands.sdk import LLM, Agent, Conversation
        from openhands.sdk.mcp.config import MCPServer
        from openhands.workspace import DockerWorkspace
        from pydantic import SecretStr

        _ensure_docker_path()
        profile_name = self.model_profile or _analyst_profile()
        resolved = resolve(profile_name, load_settings(), load_profiles())
        llm = LLM(
            usage_id="spirit-study-analyst",
            model=f"openai/{strip_model_markers(resolved.profile.model)}",
            base_url=resolved.profile.base_url,
            api_key=SecretStr(resolved.api_key),
            max_output_tokens=self.max_output_tokens,
            reasoning_effort=self.reasoning_effort,
            input_cost_per_token=(
                resolved.profile.input_price_per_mtok / 1_000_000
            ),
            output_cost_per_token=(
                resolved.profile.output_price_per_mtok / 1_000_000
            ),
        )
        agent = Agent(
            llm=llm,
            mcp_config={
                "spirit-study": MCPServer(
                    url=session.mcp_url, transport="http"
                )
            },
            include_default_tools=[],
        )
        with DockerWorkspace(
            server_image=self.server_image,
            host_port=self.host_port,
            platform=self.platform or _detect_platform(),
            detach_logs=False,
            health_check_timeout=180.0,
        ) as workspace:
            conversation = Conversation(
                agent=agent,
                workspace=workspace,
                max_iteration_per_run=self.max_iterations,
                visualizer=None,
            )
            conversation.send_message(self.task(session))
            conversation.run(timeout=self.timeout_seconds)
            _record_usage(session.analysis_ops, conversation)
