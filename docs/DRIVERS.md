# Drivers

A driver is the control-flow layer for stages 2–4. It decides **when** and **how** the
analyst, synthesis and verification calls happen. It does not choose the models, change the
packs or invent new prompts.

The baseline has **five drivers**:

| Driver | Orchestration idea | What it is meant to teach |
|---|---|---|
| Scripted (`asyncio`) | Plain Python: gather, semaphore, loop | The no-framework baseline |
| LangGraph | Explicit graph, typed state, checkpoints | Stateful graph orchestration |
| CrewAI | Agents, roles and tasks | The role/task collaboration metaphor |
| OpenHands | Sandboxed tool-using agent over MCP | Autonomy and the MCP boundary |
| Temporal | Workflow + activities + worker | Durable, distributed execution |

**AG2 is not a baseline driver.** It is the shared consultation service (P5) and the final
panel (P14). The rationale is in [AG2: service, not driver](#ag2-service-not-driver).

**Status:** all five drivers are implemented and pass the same parity test, plus the `fake`
fixture. LangGraph and Temporal use the default Python 3.14 environment; CrewAI uses
`.venv313` under Python 3.13. OpenHands runs its tests against an in-process fake runtime;
the live container path is documented in `infra/openhands/`.

| Driver | Tests | Environment |
|---|---:|---|
| Fake | parity fixture | 3.14 |
| Scripted | parity fixture | 3.14 |
| LangGraph | 6 | 3.14 |
| CrewAI | 4 | 3.13 (`UV_PROJECT_ENVIRONMENT=.venv313`) |
| OpenHands | 6 | 3.14 |
| Temporal | 4 | 3.14, in-memory test server |

## The invariant

Every driver receives the same prepared run:

- the same approved `LexemeSpec`;
- the same packs, passages and occurrence IDs;
- the same prompt templates and content hashes;
- the same model roles:

| Stage | Role | Suggested model |
|---|---|---|
| Analysis | Analyst | `deepseek-flash` |
| Synthesis | Synthesiser | `deepseek-pro` |
| Verification | Verifier | `gemini-flash` |

The driver changes the scheduling, retries, checkpointing and observability. It does not
change the analytical ensemble. That is what makes a difference attributable to orchestration
rather than to a different model mix.

Each driver writes to a **separate blackboard**. A run directory is cloned or parameterised
per driver and per repetition, so one driver's findings never leak into another's.

## Scripted driver — the baseline

**Analysis.** `asyncio.gather` over every pack, with a `Semaphore` capping in-flight calls.
Each task calls `StageOps.analyse(pack)`: render the analyst prompt, call DeepSeek Flash,
validate the `Finding` JSON, write the finding to the blackboard. Results are sorted by pack
ID afterwards.

**Synthesis.** When all packs finish, one `StageOps.synthesise(findings)` call to DeepSeek Pro.
It reads findings and resolved consultations, writes a `Definition`.

**Verification.** One `StageOps.verify(definition, findings)` call to Gemini Flash. If there
are blocking issues and the round limit is not reached, synthesis is called again with the
defects; otherwise the run ends.

**Concurrency.** `asyncio.gather` + semaphore. No framework checkpointing; the blackboard is
the durable record.

**What it teaches.** The baseline. Every later driver is compared against this cost, latency
and reliability. `tests/unit/test_driver_parity.py` runs every driver importable in the
current environment against the same frozen packs with `FakeLLM`; under 3.14 that is fake,
scripted, LangGraph, OpenHands and Temporal, and under 3.13 it is fake, scripted, OpenHands
and CrewAI.

## LangGraph driver — explicit graph and checkpoints

**Analysis.** A `Send` fan-out from an `analyse` node, one branch per pack. Each branch calls
the same `StageOps.analyse(pack)` and writes to the blackboard. A `collect` node joins the
findings.

**Synthesis.** A `synthesise` node calls `StageOps.synthesise`.

**Verification.** A `verify` node calls `StageOps.verify`. A conditional edge sends the graph
to `revise` (back to synthesis) or `end`, based on blocking issues and the round counter.

**Concurrency and persistence.** The `Send` branches run concurrently. A checkpointer persists
the typed state after each node, so a run can resume from the last completed node instead of
starting over.

**Implementation.** `drivers/langgraph_driver/` uses a `Command(goto=[Send(...)])` fan-out,
`InMemorySaver` with a serializer registered for the project contracts, and a `finalize` node
that snapshots stage usage for `build_result`. The checkpointer is per driver instance;
cross-process resume needs a shared saver. A mid-run resume records only the usage of calls
made after the resume.

**What it teaches.** Explicit state, fan-out, conditional loops and checkpointing. It produces
the same artefacts as the scripted driver.

## CrewAI driver — roles, tasks and a crew

**Analysis.** One analysis task per pack, assigned to an Analyst agent using DeepSeek Flash.
Tasks use async execution so packs can run concurrently. Task outputs are validated into the
same `Finding` contract and written to the blackboard.

**Synthesis.** A synthesis task with the analysis tasks as context, assigned to a Synthesiser
agent using DeepSeek Pro.

**Verification.** A verification task assigned to a Verifier agent using Gemini Flash. The
verifier gets a fresh context and the definition plus findings; it does not get the
synthesiser's private reasoning.

**Concurrency and persistence.** CrewAI's async tasks and task-context dependencies; the
blackboard remains the source of truth. This driver runs under Python 3.13.

**Implementation.** `drivers/crewai_driver/` uses two crews: an analysis crew with one async
task per pack plus a consultation coordinator, and a synthesis/verification crew. A
deterministic `BaseLLM` adapter emits exactly one tool call per turn, so CrewAI adds no
unaccounted provider calls; every stage call goes through `StageOps`. Findings are flattened
in pack order. The test module skips itself under Python 3.14.

**What it teaches.** How much the role/task metaphor adds over plain code, and where its
abstractions leak. CrewAI starts one thread per async task, so there is no semaphore cap
equivalent to the scripted driver.

## OpenHands driver — sandboxed tool-using agent

**Analysis.** A headless OpenHands session runs in its container and reaches the Windows MCP
server via `host.docker.internal`. The agent is configured with DeepSeek Flash and the corpus
and blackboard tools: `corpus_counts`, `search_occurrences`, `get_passage`, `get_coverage`,
`get_readings`, and `blackboard_add`/`blackboard_list`. It reads a pack, queries the corpus
through MCP and writes findings back through MCP.

**Synthesis and verification.** The host driver reads the findings the container wrote and
calls the same `StageOps.synthesise` and `StageOps.verify` as every other driver. That keeps
the comparison about how the analysis work was orchestrated, not about a second model stack.

**Concurrency and persistence.** OpenHands may delegate packs to sub-sessions where supported;
otherwise it processes them sequentially. The container never bind-mounts SQLite; MCP is the
boundary. `ss assemble` validates the final `result.json`.

**Implementation.** `drivers/openhands_driver/` starts a `ThreadingHTTPServer` MCP endpoint on
an ephemeral port, then `SdkOpenHandsRuntime` starts the pinned
`ghcr.io/openhands/agent-server:1.66.0-python` container through the SDK's `DockerWorkspace`.
The endpoint binds `0.0.0.0` and is advertised as `host.docker.internal`; the agent runs with
only MCP tools and writes findings to the blackboard. The SDK's aggregated usage is imported
into the analyst ledger. Tests use `FakeRuntime`, which posts findings through the real MCP
HTTP path. A live run needs Docker Desktop and the pulled image; no provider key is passed into
the container. See `infra/openhands/`.

**What it teaches.** How a general autonomous agent behaves when the corpus and blackboard are
exposed as tools, and what autonomy costs in reproducibility and cost.

## Temporal driver — durable workflow

**Analysis.** The workflow fans out `analyse_pack` activities, one per pack, using parallel
activity execution. Each activity calls the same `StageOps.analyse` logic, writes the finding
to the blackboard and returns it. Temporal persists the activity result in workflow history.

**Synthesis.** A `synthesise` activity calls DeepSeek Pro.

**Verification.** A `verify` activity calls Gemini Flash. The workflow loops with a bounded
timer and round counter.

**Concurrency and persistence.** A worker executes activities from a task queue. Temporal
handles retries, timeouts and resumption. The in-memory time-skipping test server exercises
the workflow and a history replay; a live kill-and-resume needs the Temporal server on
`localhost:7233`. Blackboard writes are not yet idempotent, so an activity retry after a
successful write but a lost response can collide on the deterministic entry ID.

**Implementation.** `drivers/temporal_driver/` separates `StudyWorkflow`, the activities,
worker construction and the driver runner. Activity inputs and outputs are JSON TypedDicts;
each activity rebuilds `StageOps` from a run config and returns its usage. The workflow input
carries pack IDs, not packs: activities load the frozen `packs.json` from the run directory,
which keeps the start request under Temporal's blob-size limit. The driver seeds a
`BudgetLedger` from the workflow result and assembles through `build_result`.

**What it teaches.** Durable execution and crash recovery. It is the only driver whose value is
measured by killing the worker and watching it resume.

## AG2: service, not driver

AG2 is a conversational multi-agent framework. Its distinctive strength is **agent-to-agent
discussion**: dynamic turn-taking, disagreement, a devil's advocate, a transcript and a written
conclusion.

The baseline pipeline is mostly deterministic fan-out and sequential dependencies:

- analyse every pack independently;
- join the findings;
- synthesise once;
- verify in a bounded loop.

You *can* express that in AG2 with a coordinator, an analyst, a synthesiser and a verifier, but
the analysis stage is still one analyst model processing packs. The group chat would mostly be
ceremony around deterministic `StageOps` calls. It also duplicates the place where AG2 is
genuinely valuable: the consultation board.

The decision is therefore:

- **Five baseline drivers:** scripted, LangGraph, CrewAI, OpenHands, Temporal.
- **AG2 as the shared consultation service** (P5): Gemini Flash, DeepSeek Pro and the Qwen
  devil's advocate debate escalated questions.
- **AG2 as the final panel** (P14): cross-family discussion of the run's definitions and
  remaining disagreements, followed by the thesis writer.

If we later want to study a conversational driver, it should be a **separate experiment**, not
one of the baseline five. That keeps the baseline comparison about orchestration rather than
about conversation overhead.

## Fairness rules

- Same packs, prompts and model roles for every driver.
- Temperature 0; three runs per driver; report medians and spread.
- Consultation off for the five-driver baseline.
- Each driver and repetition gets its own blackboard.
- Every driver produces the same `StudyResult` schema and passes `ss assemble`.
- A difference in cost, latency or reliability is attributed to the driver; a difference in
  the model ensemble is a bug in the experiment.

## Artefact parity

The comparison is only meaningful if every driver produces the same shape:

```text
runs/<spec>/<driver>/<run>/
  run.json          frozen inputs and hashes
  packs.json
  blackboard.sqlite
  result.json       definitions, verification rounds, usage, stages
```

`ss assemble` rejects a result that cites a missing finding, a missing occurrence or a
verification target that does not exist. That is the parity gate.

## Status

All five drivers are implemented and parity-tested. LangGraph and Temporal run in the default
environment; CrewAI runs under 3.13 in `.venv313`. The live OpenHands container and live
Temporal server paths are documented but not exercised because Docker is stopped. AG2 remains
the consultation service (P5) and the final panel (P14).
