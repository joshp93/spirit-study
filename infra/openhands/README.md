# OpenHands live runtime

This directory documents the container boundary used by
`spirit_study.drivers.openhands_driver.OpenHandsDriver`.

## Boundary

```text
host                                      agent-server container
──────────────────────────────────────    ─────────────────────────
OpenHandsDriver                           OpenHands agent
  ├─ McpService(corpus.sqlite,            reads corpus with corpus_* tools
  │              blackboard.sqlite)       writes findings with blackboard_add
  └─ McpEndpoint 0.0.0.0:<port>/mcp  ◄─── POSTs JSON-RPC to
                                             host.docker.internal:<port>/mcp
```

- The driver starts a threaded MCP endpoint on an ephemeral port, bound to
  `0.0.0.0` for a live run and advertised to the container as
  `host.docker.internal`.
- `SdkOpenHandsRuntime` starts the agent-server container with the OpenHands
  SDK's `DockerWorkspace`. The container runs the tools; the model call runs in
  the SDK process on the host.
- No SQLite file or run directory is mounted into the container. MCP is the
  only data boundary.

## Image and SDK

Pinned versions:

| Component | Version |
|---|---|
| `openhands-sdk` / `openhands-workspace` / `openhands-tools` | 1.66.0 |
| `ghcr.io/openhands/agent-server` | `1.66.0-python` |

Pull the image once (it is large):

```powershell
docker pull ghcr.io/openhands/agent-server:1.66.0-python
```

Install the Python stack:

```powershell
uv sync --extra dev --extra langgraph --extra temporal --extra openhands
```

The `openhands` extra is tagged for Python 3.14 in this project so it does not
conflict with the Python 3.13 CrewAI environment.

## Run

```powershell
uv run ss run --driver openhands --run runs/<id> --force
```

The driver resolves the analyst profile from `models.yaml`, starts the
container, hands it the MCP URL, waits for the conversation, then reads the
findings from the blackboard and runs synthesis and verification through the
normal `StageOps` path.

Docker Desktop must be running. The runtime adds
`C:\Program Files\Docker\Docker\resources\bin` to `PATH` when the Docker CLI is
not already available, which also makes the `docker-credential-desktop` helper
work.

## Model and usage

The SDK builds the LLM from the project's `models.yaml` profile (analyst role,
`deepseek-flash` by default) and reads credentials from `.env`. The container
never receives a provider key.

The SDK's aggregated token usage is imported into the analyst stage ledger
after the conversation, so OpenHands contributes to `usage_total` and cost like
the other drivers. The SDK's `Metrics` cost mapping uses the same per-million
prices as `config/pricing.py`.

## Limits

- The agent has only the MCP tools (`include_default_tools=[]`), no bash or
  file editor from the host perspective.
- The task gives the agent one bounded occurrence and passage sample per pack,
  not the full corpus. It asks for exactly one finding per pack and then stops.
- `max_iteration_per_run` defaults to 12; the corpus tools remain available but
  the task tells the agent not to enumerate the corpus.
- Findings are validated into the same `Finding` contract; malformed payloads
  fail the run rather than entering the artefact.
- The OpenHands agent analyses at its own granularity; it does not use the
  per-pack analyst prompt. That is the point of this driver, and it is recorded
  as a driver difference rather than hidden.
