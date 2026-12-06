# OpenHands live runtime

This directory documents the container boundary used by
`spirit_study.drivers.openhands_driver.OpenHandsDriver`. The driver never gives
the container access to SQLite. The only data path is an MCP HTTP endpoint on
the host.

## Boundary

```
host                                     container
───────────────────────────────────────  ─────────────────────────────
OpenHandsDriver                          OpenHands agent
  ├─ McpService(corpus.sqlite,           reads corpus with corpus_* tools
  │              blackboard.sqlite)      writes findings with blackboard_add
  └─ McpEndpoint 127.0.0.1:<port>/mcp ◄── POSTs JSON-RPC to
                                            host.docker.internal:<port>/mcp
```

- The driver binds an MCP endpoint to an ephemeral port for each run and
  injects its URL into the runtime.
- The container reaches it as
  `http://host.docker.internal:<port>/mcp`. Docker Desktop on Windows and macOS
  resolves `host.docker.internal` automatically. On Linux the driver adds
  `--add-host=host.docker.internal:host-gateway`.
- A host-bound server defaults to `127.0.0.1`. For a live container run, bind
  the server to `0.0.0.0` and advertise `host.docker.internal` with
  `mcp_public_host`; the container must not receive the bind address as its
  destination:
  `OpenHandsDriver(runtime, mcp_host="0.0.0.0", mcp_public_host="host.docker.internal")`.
  Binding to `0.0.0.0` exposes the blackboard on the local network, so do it
  only on a trusted machine.

## What the container may and may not touch

- Allowed: the MCP URL and the corpus tools it exposes.
- Forbidden: bind-mounting `data/study.sqlite` or `runs/*/blackboard.sqlite`.
  There is deliberately no volume for either database. The blackboard is
  written only through `McpService.blackboard_add`.
- The run directory is not mounted. The agent receives its task text and the
  MCP URL, nothing else.

## Image and headless invocation

The driver launches the container image configured on
`DockerOpenHandsRuntime.image`. Pin a released tag in your environment; the
default in code is a `latest` reference and is not suitable for reproducible
runs.

The runtime invokes the headless entry point:

```bash
docker run --rm \
  --add-host=host.docker.internal:host-gateway \
  -e LLM_MODEL \
  -e LLM_API_KEY \
  -e LLM_BASE_URL \
  -e SPIRIT_STUDY_MCP_URL \
  <image> \
  python -m openhands.core.main -t "<rendered task>"
```

The task tells the agent to use only the MCP server, write one finding per
pack with `blackboard_add`, and resolve each finding with
`blackboard_resolve`. The driver reads the findings back from the blackboard
after the container exits.

> Verify the headless entry point and MCP registration syntax against the
> OpenHands release you pin. Both have changed across releases.

## MCP registration inside OpenHands

The agent must be configured with an HTTP MCP server whose URL is
`${SPIRIT_STUDY_MCP_URL}` (the driver passes this variable into the container).
Register it as a JSON-RPC / streamable-HTTP MCP server in the OpenHands agent
configuration. Do not substitute the stdio transport for this driver: the
endpoint is HTTP-only.

## Model environment variables

The driver forwards these by name, so values are read from the host process
environment and never appear in the docker command line:

| Variable | Purpose |
| --- | --- |
| `LLM_MODEL` | Model id, e.g. a DeepSeek or Gemini OpenAI-compatible id. |
| `LLM_API_KEY` | Provider key. Read from `LLM_API_KEY` by default. |
| `LLM_BASE_URL` | Optional OpenAI-compatible base URL. |
| `SPIRIT_STUDY_MCP_URL` | Injected per run by the driver. |

Model access in this project is DeepSeek and Gemini through OpenAI-compatible
endpoints. Never place a real key in this directory or in the example config.

## Configuring the runtime

`DockerOpenHandsRuntime` accepts:

- `image` — pinned OpenHands image.
- `model` — value for `LLM_MODEL`.
- `base_url` — optional `LLM_BASE_URL`.
- `api_key_env` — host variable to read the key from (default `LLM_API_KEY`).
- `extra_env` — additional variables forwarded by name.
- `extra_args` — extra `docker run` arguments (for example sandbox runtime
  settings required by your OpenHands release).

Example:

```python
from spirit_study.drivers.openhands_driver import (
    DockerOpenHandsRuntime,
    OpenHandsDriver,
)

runtime = DockerOpenHandsRuntime(
    image="docker.all-hands.dev/all-hands-ai/openhands:0.xx",
    model="deepseek-flash",
    base_url="https://api.deepseek.com/v1",
)
driver = OpenHandsDriver(
    runtime,
    mcp_host="0.0.0.0",
    mcp_public_host="host.docker.internal",
)
```

## Manual MCP check

The same endpoint can be exercised without a container:

```bash
uv run ss mcp serve --run runs/<id> --transport http --port 8766
curl -s http://127.0.0.1:8766/health
```

Then POST JSON-RPC to `http://127.0.0.1:8766/mcp`, for example a
`tools/list` request.

## Remaining work for a live run

1. Start Docker Desktop and pull the pinned image manually. The driver never
   pulls on its own.
2. Register the HTTP MCP server inside OpenHands and confirm the pinned
   release supports streamable HTTP MCP.
3. Provide `LLM_API_KEY` and related variables in the host environment.
4. Wire `openhands` into `drivers/registry.py` (owned elsewhere) so the CLI can
   resolve the driver.
5. For a live run, bind with `mcp_host="0.0.0.0"` and advertise
   `mcp_public_host="host.docker.internal"` so the container receives a
   reachable URL.
6. Confirm the analyst usage ledger: model calls made inside the container are
   reported by OpenHands, not by the host's `BudgetLedger`, so analyst usage in
   the result is zero until container usage is imported.
