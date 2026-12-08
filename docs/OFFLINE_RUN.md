# Offline run

P4 adds the prepared-run boundary, the blackboard, the MCP tool server and a deterministic
fake driver. The result is a complete study run with **zero network calls**: every analyst
finding is a blackboard entry, synthesis reads the board, verification checks the result, and
`result.json` validates against the corpus.

## Commands

```powershell
uv run ss prepare-run --out runs/test-offline --approve
uv run ss run --driver fake --run runs/test-offline
uv run ss run --driver scripted --llm fake --run runs/test-offline --force
uv run ss run --driver langgraph --llm fake --run runs/test-offline --force
UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 --extra crewai `
  ss run --driver crewai --llm fake --run runs/test-offline --force
uv run ss assemble --run runs/test-offline
```

`prepare-run` accepts:

| Option | Meaning |
|---|---|
| `--out PATH` | Run directory. Defaults to `runs/<run-id>`. |
| `--run-id ID` | Name to use when `--out` is omitted. |
| `--spec PATH` | JSON or YAML `LexemeSpec`. Defaults to the built-in scope. |
| `--token-budget N` | Pack budget; default 20,000. |
| `--seed N` | Recorded in the manifest; default 0. |
| `--approve` | Mark the scope approved. Without it, preparation fails. |
| `--force` | Replace an existing run directory. |

`run` accepts `--driver fake` and `--run`. `--force` clears the blackboard and replaces
`result.json`.

## Run directory

```text
runs/<run-id>/
  run.json                  manifest: spec, hashes, pack summaries, prompt records
  packs.json                frozen pack payloads (passages and occurrences)
  prompts/
    analyst.md              template copies, pinned by hash
    synthesis.md
    verification.md
    rendered/
      analyst_pack-001.txt  rendered analyst prompts for inspection
      ...
  blackboard.sqlite         entry table
  result.json               StudyResult written by the driver
```

`run.json` records:

- the approved `LexemeSpec` and its content hash;
- the hash of `packs.json`;
- one `PackSummary` per pack;
- one `PromptRecord` per template and per rendered prompt;
- the occurrence count and the seed.

`ss prepare-run` refuses to run without `--approve`. It also refuses to prepare if the
`passage` table is missing, so `ss contexts` must run first. The run directory is frozen: a
driver cannot silently change the packs or the prompts.

## Blackboard

The blackboard is a per-run SQLite file with one `entry` table:

| Field | Meaning |
|---|---|
| `entry_id` | Stable ID, e.g. `finding:fake-pack-001-all` |
| `run_id` | The prepared run |
| `kind` | `question`, `finding`, `consultation` or `decision` |
| `status` | `open`, `investigating`, `resolved` or `abandoned` |
| `owner` | The worker holding the lease |
| `lease_expires_at` | When the claim expires |
| `parent_id` | Optional link to a question or decision |
| `author_agent` | Who wrote it |
| `model_profile` | Which model profile produced it |
| `payload` | The structured content |

Leases are the work-in-progress mechanism. `claim` sets `investigating` and a lease; a second
claim fails while the lease is live; `expire_leases` returns expired rows to `open`. Findings
and decisions are written and immediately `resolved`; questions remain `open` until a
consultation service or a human answers them.

In the fake run the board ends with **7 entries: 5 findings and 2 decisions** (the definition
and the verification round), with **0 open entries**.

## MCP server

The MCP server exposes the corpus and the blackboard over JSON-RPC 2.0:

```powershell
uv run ss mcp serve --run runs/test-offline --transport stdio
uv run ss mcp serve --run runs/test-offline --transport http --port 8766
```

| Tool | Purpose |
|---|---|
| `corpus_counts` | Count focus occurrences by corpus and Strong's base |
| `search_occurrences` | Search occurrences by base or book |
| `get_passage` | Read one passage and its occurrence IDs |
| `get_coverage` | Read witness coverage rows |
| `get_readings` | Read the witness readings aligned to one occurrence |
| `blackboard_list` | List entries by kind and status |
| `blackboard_get` | Read one entry |
| `blackboard_add` | Append an entry |
| `blackboard_claim` | Lease an open entry |
| `blackboard_release` | Return a claimed entry to open |
| `blackboard_resolve` | Resolve an entry and merge a payload |
| `blackboard_abandon` | Abandon an entry with a reason |
| `blackboard_expire` | Return expired leases to open |

The stdio transport uses newline-delimited JSON-RPC. The HTTP transport accepts `POST /mcp`
and exposes `GET /health`. The full OpenHands streamable-HTTP/SSE transport is a P11 concern;
the tool surface and dispatch logic are already shared.

## Fake driver

`pipeline/fake.py` is a deterministic canned LLM. It never opens a socket. For each pack it
returns one structural finding citing up to three occurrences; synthesis returns one
placeholder definition; verification accepts it. A run makes **7 calls**: 5 analyst calls,
1 synthesis, 1 verification.

`result_content_hash` hashes definitions, verification, usage and the spec while excluding
stage timestamps and the approval time. Two fake runs over the same prepared directory
therefore produce the same content hash.

The fake definition is explicitly a **structural placeholder**, not a research claim. Its
purpose is to prove the pipeline, the blackboard and the artefact validation without spending
a token.

## Scripted driver

`drivers/scripted_driver/runner.py` is the no-framework baseline. It runs the same
`StageOps` calls as the fake driver, but schedules the analysts with `asyncio.gather` under a
semaphore (three in flight by default), then runs synthesis and up to two verification rounds.
When a verification round has blocking issues, synthesis is called again with those issues in
the prompt; the revision is written to a separate blackboard entry.

`--llm auto` selects the fake client for the fake driver and the live client for every other
driver. Use `--llm fake` to exercise the scripted control flow without network calls, or
`--llm live` to run the real ensemble.

The parity test runs every driver importable in the current environment against the same fake
LLM and asserts that definitions, verification rounds and usage are identical, excluding only
the driver name and stage timings. Under Python 3.14 it covers fake, scripted, LangGraph,
OpenHands and Temporal; under Python 3.13 it covers fake, scripted, OpenHands and CrewAI.
A live call is metered by the same path; see [Budget and probe](BUDGET.md).

OpenHands needs Docker for a real runtime; its tests inject `FakeRuntime` and exercise the real
MCP HTTP boundary. Temporal needs the server on `localhost:7233` for a live run; its tests use
the in-memory time-skipping server and a replay check.

## Consultation

P5 adds the question lifecycle to the same offline run:

```powershell
uv run ss ask --run runs/test-offline --question "Is this breath or spirit?" `
  --complexity high --why "Ambiguous usage"
uv run ss consult serve --run runs/test-offline --runner fake
uv run ss run --driver fake --run runs/test-offline --consult --consult-deadline 30
```

The fake panel writes a `Consultation` entry. Synthesis cites it in
`Definition.supporting_consultations`, and `ss assemble` rejects a citation that is not on the
blackboard. The real AG2 Classic panel uses the optional extra and Python 3.13:

```powershell
uv run --python 3.13 --extra ag2 ss consult serve --run runs/test-offline --runner ag2
```

See [Consultation panel](CONSULTATION.md) for the lifecycle and bounds.

## Tests

The P4–P7 tests cover:

- blackboard append, claim, duplicate-claim rejection, release, lease expiry and payload merge;
- prompt rendering, content hashes and template copying;
- prepare-run file layout, spec and pack hashes, and rejection of unapproved specs;
- fake-run determinism and result validation;
- MCP tool dispatch for corpus queries and blackboard read/write;
- ledger arithmetic, caps and thread safety;
- live-client usage parsing, marker stripping, JSON fallback and provider refusals;
- scripted concurrency, the revision loop and driver parity;
- LangGraph fan-out, checkpoint resume and revision;
- CrewAI crews, deterministic tool dispatch and revision;
- OpenHands MCP boundary and malformed-payload rejection;
- Temporal workflow, revision loop and history replay;
- compact pack-prompt projection and UTF-8 rendering;
- one-shot contract repair retry;
- comparison medians, spread and research-content parity;
- run review payloads, pack attribution and consultation transcripts;
- final panel reviews, thesis traceability and audit failures;
- idempotent blackboard writes and the live event log.

`uv run pytest` reports **197 passed, 1 skipped** under Python 3.14; the CrewAI module is
skipped because CrewAI requires 3.13. Its four tests pass under `.venv313`, so **201 tests**
run across the two environments. Ruff is clean in both.
