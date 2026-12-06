"""OpenHands runtimes: the injectable boundary that drives the agent.

The driver owns the MCP endpoint and the run's blackboard. A runtime owns the
agent: it reads corpus data and writes findings through that endpoint. The
live runtime launches a container; the fake runtime runs in-process.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from spirit_study.contracts.run import Pack
from spirit_study.pipeline.stages import StageOps

DEFAULT_IMAGE = "docker.all-hands.dev/all-hands-ai/openhands:latest"
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_API_KEY_ENV = "LLM_API_KEY"
DEFAULT_TIMEOUT_SECONDS = 1800.0
MCP_URL_ENV = "SPIRIT_STUDY_MCP_URL"

DEFAULT_TASK = (
    "You are the analyst for spirit-study run {run_id}.\n"
    "Your only data boundary is the MCP server at {mcp_url}. Use its corpus "
    "tools to inspect passages and occurrences. Never open SQLite files and "
    "never read the run directory directly.\n"
    "For each frozen pack ({pack_ids}) call the corpus tools as needed, then "
    "write every finding with blackboard_add using kind 'finding' and "
    "entry_id 'finding:<finding_id>'. Each finding must cite occurrence IDs "
    "from its pack. Call blackboard_resolve for each finding when it is final."
)


class McpHttpClient:
    """A synchronous JSON-RPC client for a spirit-study MCP endpoint."""

    def __init__(self, url: str, timeout_seconds: float = 60.0):
        self.url = url
        self.timeout_seconds = timeout_seconds
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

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
            with self._opener.open(http_request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"MCP request to {self.url} failed: {exc}") from exc
        if "error" in payload:
            raise RuntimeError(f"MCP error: {payload['error']}")
        result = payload["result"]
        if result.get("isError"):
            raise RuntimeError(f"MCP tool {name} failed: {result['content'][0]['text']}")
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


@dataclass
class DockerOpenHandsRuntime:
    """Launch the OpenHands container against the run's MCP endpoint.

    The API key is read from the environment and forwarded to the container by
    name, so it never appears in the process command line.
    """

    image: str = DEFAULT_IMAGE
    model: str = DEFAULT_MODEL
    base_url: str | None = None
    api_key_env: str = DEFAULT_API_KEY_ENV
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    extra_env: dict[str, str] = field(default_factory=dict)
    extra_args: tuple[str, ...] = ()

    def run(self, session: RuntimeSession) -> None:
        """Run the container and raise when it exits unsuccessfully."""
        command, environment = self._invocation(session)
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            env=environment,
            timeout=self.timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise RuntimeError(f"OpenHands container exited {completed.returncode}: {detail}")

    def _invocation(self, session: RuntimeSession) -> tuple[list[str], dict[str, str]]:
        """Build the docker command and the environment it forwards."""
        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            raise ValueError(f"set {self.api_key_env} before a live OpenHands run")
        environment = dict(os.environ)
        environment["LLM_MODEL"] = self.model
        environment["LLM_API_KEY"] = api_key
        environment[MCP_URL_ENV] = session.mcp_url
        forwarded = ["LLM_MODEL", "LLM_API_KEY", MCP_URL_ENV]
        if self.base_url:
            environment["LLM_BASE_URL"] = self.base_url
            forwarded.append("LLM_BASE_URL")
        environment.update(self.extra_env)
        forwarded.extend(self.extra_env)

        command = [
            "docker",
            "run",
            "--rm",
            "--add-host=host.docker.internal:host-gateway",
        ]
        for name in forwarded:
            command.extend(["-e", name])
        command.extend(self.extra_args)
        command.extend(
            [
                self.image,
                "python",
                "-m",
                "openhands.core.main",
                "-t",
                self._task(session),
            ]
        )
        return command, environment

    def _task(self, session: RuntimeSession) -> str:
        """Render the analyst task for one run."""
        return DEFAULT_TASK.format(
            run_id=session.run_id,
            mcp_url=session.mcp_url,
            pack_ids=", ".join(sorted(pack.pack_id for pack in session.packs)),
        )
