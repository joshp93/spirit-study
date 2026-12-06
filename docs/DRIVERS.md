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

**Status:** `fake` (the offline fixture) and `scripted` are implemented. `langgraph`,
`crewai`, `openhands` and `temporal` are planned for Wave 2 and must pass the same parity
test before they count as complete.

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
and reliability. `tests/unit/test_driver_parity.py` asserts that the fake and scripted drivers
produce the same research content; each new driver is added to that test.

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

**What it teaches.** Explicit state, fan-out, conditional loops and checkpointing. It should
produce the same artefacts as the scripted driver.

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

**What it teaches.** How much the role/task metaphor adds over plain code, and where its
abstractions leak.

## OpenHands driver — sandboxed tool-using agent

**Analysis.** A headless OpenHands session runs in its container and reaches the Windows MCP
server via `host.docker.internal`. The agent is configured with DeepSeek Flash and the corpus
and blackboard tools: `corpus_counts`, `search_occurrences`, `get_passage`, `get_coverage`,
`get_readings`, and `blackboard_add`/`blackboard_list`. It reads a pack, queries the corpus
through MCP and writes findings back through MCP.

**Synthesis.** A separate OpenHands session with DeepSeek Pro reads the blackboard and writes
the definition.

**Verification.** A separate session with Gemini Flash checks it. The driver must not let one
agent verify its own synthesis.

**Concurrency and persistence.** OpenHands may delegate packs to sub-sessions where supported;
otherwise it processes them sequentially. The container never bind-mounts SQLite; MCP is the
boundary. `ss assemble` validates the final `result.json`.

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
handles retries, timeouts and resumption. Kill the worker mid-run and the workflow resumes from
the last completed activity without repeating it. Blackboard writes must be idempotent because
an activity may retry.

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

P4 provides the prepared-run boundary, the blackboard, the fake driver and the MCP server.
The five drivers are implemented in P7–P12, excluding the retired P10. AG2 remains the
consultation service (P5) and the final panel (P14).
