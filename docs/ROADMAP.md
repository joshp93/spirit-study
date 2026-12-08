# Spirit Study — Roadmap & Status

**Status:** H0, P0, P1, P2, P2.5, P3, P4, P5, P6 (reduced), P7 and Wave 2
(P8, P9, P11, P12) complete. Wave 3 (P13) is nearly complete: comparison tooling, the offline
matrix, prompt compaction and the three-run live matrix for all five drivers are done; the
separate consultation experiment remains.

**Plan of record:** `C:\Users\Joshu\.claude\plans\dreamy-mapping-tide.md`

---

## Completed

### H0 — Host setup ✅

Required by **Temporal and OpenHands** only. The other three drivers do not need Docker.

- [x] WSL2 installed; `wsl -l -v` shows Ubuntu-24.04 on `VERSION 2`
- [x] Docker Desktop installed with the WSL 2 engine
- [x] `docker run --rm hello-world` succeeds
- [x] `GEMINI_API_KEY` configured; `ss profiles` reports `gemini-flash ready`
- [x] Temporal stack in `infra/temporal/` — server on **7233**, UI on **8080** (HTTP 200)

Docker Desktop must be running before `docker compose up -d`. The stack uses
`temporalio/auto-setup:1.29.7`, `temporalio/ui:2.59.0`, and `postgres:16-alpine`.

### P0 — Skeleton ✅

Project layout, configuration, model profiles (DeepSeek + Gemini), Pydantic contracts, CLI, tests.

### P1 — Corpus ✅

STEPBible download, TAHOT/TAGNT parsing, SQLite store, and the hard count gate.

| Measure | Expected | Actual |
|---|---:|---:|
| OT tokens (H7307 + H7308) | 389 | 389 |
| NT amalgam tokens (G4151) | 385 | 385 |
| NT in SBLGNT | 377 | 377 |
| Variant-only readings | 2 | 2 |

Also fixed: STEPBible codes Nahum as `Nam`, not `Nah`; every Nahum token had been tagged
`corpus_section = Unknown`.

### P2 — Clause-aware context ✅

- Downloaded Macula Greek (28 files) and the 227 Hebrew chapters containing occurrences.
- Ingested **250,427 Macula tokens, 69,231 clauses, 13,849 sentences**.
- Aligned all 774 focus occurrences: **750 direct, 22 nearest, 0 sentence-only, 2 unmapped**
  (recomputed in P3 after the org-reference fix; the earlier 724/36/12 split used English
  verse numbers for Hebrew).
- Implemented clause-unit expansion for both corpora: units are maximal runs of consecutive tokens
  sharing an innermost clause; expansion is balanced on both sides to a 120-token floor (600 cap).
- Hebrew is no longer verse-shaped: Gen 1:2 now spans **GEN 1:1!1 → 1:7!17**; Ezekiel 37:9 spans
  **EZK 37:6!10 → 37:11!4**.
- Built **760 passages** covering all 774 occurrences; 2 fallbacks (±3 verses).
- Packing: **5 packs, 92,988 tokens, largest 19,942** against a 20k budget.
- Expansion is capped at ±1 chapter, so it cannot skip an un-ingested chapter.
- Files: `context/align.py`, `context/units.py`, `context/windows.py`, `context/packing.py`,
  `ingest/syntax/macula.py`.
- Tests passing; Ruff clean (the suite is 90 tests after P4).

### P3 — Editions, witnesses, DSS, alignment, coverage ✅

- [x] Reconstruct per-word edition readings from TAGNT (membership + `»`/`«` displacement)
- [x] Ingest CNTR early witnesses (130 class 1 transcriptions)
- [x] Ingest Sinaiticus (01), Vaticanus (03) and the other CNTR class 1 witnesses
- [x] Ingest ETCBC DSS (Text-Fabric, CC BY-NC 4.0)
- [x] Implement `text/alignment.py`: deterministic sequence alignment with confidence
- [x] Exclude low-confidence alignments and log them
- [x] Build per-witness coverage tables (book/chapter/verse presence)
- [x] Flag variant-sensitive verses
- [x] Record licence and attribution per source; write `NOTICE`
- [x] Add a proper Hebrew ↔ English versification map for the WEB join
- [x] Add `ss editions`, `ss versification`, `ss witnesses` and `ss coverage`
- [x] Tests: alignment confidence, coverage accounting, lacuna ≠ absence (32 new tests; 68 total)

| Measure | Value |
|---|---:|
| Edition memberships | 1,097,636 |
| Focus-edition rows | 3,080 |
| CNTR files / verses / words | 130 / 41,956 / 714,590 |
| DSS scrolls / verses / words | 240 / 9,211 / 164,442 |
| Witnesses | 370 |
| Coverage rows | 2,693 |
| Aligned / agrees | 2,034 / 2,034 |
| Absent (gap in a present verse) | 24 |
| Excluded (low confidence) | 43 |
| Lacuna / not covered | 6,975 / 134,334 |
| Variant-sensitive verses | 20 |

**Exit evidence:** the alignment confidence histogram is printed by `ss witnesses`; excluded
rows are stored with method `excluded`; coverage is stored per witness/book/chapter; an
absence reading requires a `present` verse and at least 0.7 confidence. Every DSS verse is
`lacunose`, so DSS can never produce an absence claim.

### P4 — Contracts, prompts, blackboard, MCP server, fake driver ✅

- [x] Finalise contracts: `Passage`, `Reading`, `Coverage`, `BlackboardEntry`, `AnalystInput`
- [x] Add run contracts: `Pack`, `PackSummary`, `PromptRecord`, `RunManifest`
- [x] Add model seam: `LLMRequest`, `LLMResponse`, `LLMClient`
- [x] Prompt registry with rendered prompts and content hashes
- [x] Blackboard store with `kind`, `status`, `owner`, `lease_expires_at`
- [x] Lease expiry returns entries to `open`
- [x] MCP server exposing corpus queries and blackboard read/write
- [x] `pipeline/fake.py`: deterministic canned LLM for offline runs
- [x] Implement `ss prepare-run` and `ss run --driver fake`
- [x] Implement `ss assemble` validation
- [x] Tests: blackboard leases, prompt hashes, fake-run determinism (22 new tests; 90 total)

| Measure | Value |
|---|---:|
| Packs | 5 |
| Occurrences | 774 |
| Prompt templates / rendered prompts | 3 / 5 |
| Blackboard entries | 7 (5 findings, 2 decisions) |
| LLM calls in the fake run | 7 |
| Open entries after the run | 0 |
| MCP tools | 13 |
| Test suite | 90 |

**Exit evidence:** `ss prepare-run --out runs/test-offline --approve` writes a frozen run
directory; `ss run --driver fake --run runs/test-offline` completes with zero network calls and
writes `result.json`; `ss assemble --run runs/test-offline` validates every definition and
citation; every analyst finding is a blackboard entry. The MCP stdio server answers
`initialize`, `tools/list` and `tools/call` against the same corpus and blackboard.

### P5 — AG2 consultation service ✅

- [x] `consult/policy.py`: escalate only `complexity: high`, `confidence: low`, or disagreement
- [x] `consult/service.py`: claim, run, write back, lease expiry, deadline waiting
- [x] Poll open `Question` entries; bound questions, turns and tokens
- [x] Write `Consultation` entries back with participants and model profiles
- [x] Add `ss ask` and `ss consult serve --run <id>`
- [x] Synthesis waits for outstanding consultations to a deadline, then records unresolved ones
- [x] `Definition.supporting_consultations`; `ss assemble` validates cited consultations
- [x] `consult/ag2_panel.py`: AG2 Classic group chat behind the optional `ag2` extra
- [x] `consult/fake_panel.py`: deterministic offline panel for tests
- [x] Tests: question lifecycle, bounded turns, lease expiry, provenance, deadline (9 new; 100 total)

| Measure | Value |
|---|---:|
| Default questions per run | 5 |
| Default turns per consultation | 6 |
| Default token budget per consultation | 4,000 |
| Default lease | 120 s |
| Offline panel transcript | 3 turns |
| Live AG2 smoke test | 3 turns, medium confidence, dissent recorded |
| Test suite | 100 |

**Exit evidence:** `runs/test-consult` raises a question, the fake panel writes a
`Consultation`, synthesis cites it in `supporting_consultations`, and `ss assemble` validates
the result. `runs/test-unresolved` runs with `--consult-deadline 0.2` and records the unanswered
question in `result.unresolved_disputes`.

AG2 Classic is wired through the optional `ag2` extra and requires Python 3.13:

```powershell
uv run --python 3.13 --extra ag2 ss consult serve --run <id> --runner ag2
```

A live panel smoke test passed under Python 3.13: Gemini Flash, DeepSeek Pro and the Qwen
devil's advocate produced three turns, a medium-confidence conclusion and recorded dissent.
Keep the token budget generous; DeepSeek Pro spends tokens on reasoning, so a very small
`--max-tokens` can leave its visible content empty.

### P6 — Metering and capability probe ✅ (reduced scope)

- [x] `budget/ledger.py`: thread-safe per-stage usage and optional local caps
- [x] `llm/openai_compat.py`: live client for every OpenAI-compatible profile
- [x] `usage` parsed on every call, priced with `config/pricing.py`, accumulated per stage
- [x] Strip `[1m]` and similar context markers before a model id reaches a request body
- [x] `budget/probe.py`: chat completions, JSON mode, seed, tool calling, streaming
- [x] `ss probe --all`
- [x] Typed provider errors: a 402/429 quota refusal exits cleanly and preserves the blackboard
- [x] No forwarding proxy needed: OpenHands imports SDK usage and the other drivers use `StageOps`

| Measure | Value |
|---|---:|
| Profiles probed live | 4 |
| Chat + JSON + seed | `deepseek-flash`, `deepseek-pro`, `qwen-max` |
| Tool calling + streaming (`--full`) | supported by all three |
| `gemini-flash` | HTTP 402, prepayment credits depleted |
| Test suite | 201 (197 + 4) |

**Exit evidence:** `ss probe --all` writes `reports/capability-matrix.json`, and
`ss probe --profile ... --full` writes `reports/capability-matrix-full.json`. A missing
credential or provider refusal is recorded as `ready: false` with the provider message; the
command does not stack-trace. The client maps quota refusals to `ProviderRefusedError`, and
`ss run` explains that the blackboard is preserved.

Prices in `models.yaml` are USD per million tokens and were checked on 2026-12-06: DeepSeek
Flash $0.30/$1.20, DeepSeek Pro $1.32/$3.96, Gemini Flash $0.75/$3.75, Qwen Max $2.00/$6.00.
DeepSeek uses peak cache-miss rates, so the cost estimate is a conservative upper bound.

### P7 — Scripted driver ✅

- [x] `drivers/scripted_driver/runner.py`: `asyncio.gather` with a semaphore
- [x] `StageOps` is thread-safe under concurrent analysts (ledger lock, blackboard lock)
- [x] Synthesis ↔ verification loop with blocking-issue feedback and a round limit
- [x] `ss run --driver scripted --llm fake|live`
- [x] `drivers/registry.py` lists all five baseline drivers; planned names fail clearly
- [x] Parity harness: fake and scripted produce identical research content

| Measure | Value |
|---|---:|
| Default analyst concurrency | 3 |
| Default verification rounds | 2 |
| Offline scripted calls | 7 |
| Offline scripted result | valid; 1 definition, 1 round |
| Test suite | 201 (197 + 4) |

**Exit evidence:** `runs/wave1-scripted` was prepared, run with
`--driver scripted --llm fake`, and validated by `ss assemble`. `test_driver_parity.py`
compares fake and scripted artefacts while excluding only the driver name and stage timings.

**Live-path finding (updated after compaction).** The original analyst prompt was about
**500k tokens for one pack**, because every Hebrew and Greek character was ASCII-escaped as
`\uXXXX` and the JSON carried redundant metadata. `pipeline/pack_prompt.py` now emits a compact
UTF-8 payload: the largest pack is 190,199 characters, and one live DeepSeek Flash call used
**91,289 input tokens**, returned 11 findings and 6 questions, and cost about **$0.040**.
`max_tokens` defaults to 65,536 because thinking mode consumes much of the completion budget,
and structured replies get one repair retry. Gemini is still out of prepayment credits, so the
configured full role ensemble is not currently runnable.

### P2.5 — Review UI ✅

- Ingested the **World English Bible**: 31,098 canonical verses (apocrypha excluded).
- `uv run ss ui` generates a self-contained page at `reports/context-review.html`; with the local
  `runs/` tree it is about 6.9 MB and carries 774 occurrences, 760 passages and 22 runs.
- Search across reference, surface, gloss, original context and WEB text.
- Filters: corpus, book, alignment method, sense letter.
- Side-by-side original-language window and WEB rendering, with the focus token highlighted by
  Macula rowid.
- Collapsible key explaining every sense letter (G/H/I/J) and every alignment method, with tooltips.
- Run tabs for **Analyst findings**, **Synthesis** and the **Consultation panel**, filtered by run,
  pack, confidence, analyst, cited status, question status and free text. Consultation questions,
  conclusions and full transcripts are visible.
- The page is a **static snapshot**; regenerate it after any data or blackboard change.

---

## Current data

| Measure | Value |
|---|---:|
| STEPBible tokens | 447,379 |
| Macula tokens | 250,427 |
| Macula clauses | 69,231 |
| Macula sentences | 13,849 |
| Focus occurrences | 774 |
| Occurrences with a passage | 774 |
| Passages | 760 |
| Fallback passages | 2 |
| WEB verses | 31,098 |
| Packs | 5 (92,988 tokens) |
| Edition memberships | 1,097,636 |
| Witnesses | 370 (130 CNTR + 240 DSS) |
| Witness verses | 51,163 |
| Coverage rows | 2,693 |
| Witness alignments | 143,410 |
| Variant-sensitive verses | 20 |
| Database size | see `data/study.sqlite` |

---

## Model roles (suggested setup)

Role assignments live in `src/spirit_study/config/models.yaml` under `roles:`. That is the only file to
edit to change them; the pipeline reads the assignment at run time and no code changes are needed.

| Role | Profile | Why |
|---|---|---|
| Bulk analysts | `deepseek-flash` | cheapest; no free-tier pressure |
| Synthesis | `deepseek-pro` | strong and cheap |
| Verification | `gemini-flash` | different family from synthesis; small call count fits the free tier |
| Devil's advocate | `qwen-max` | third lineage; low volume; challenges framing |
| Panel | `deepseek-pro`, `gemini-flash`, `qwen-max` | cross-family discussion |
| Thesis writer | `deepseek-pro` | strong writing; audited for no new claims |

As of 2026-12-06 `gemini-flash` refuses with HTTP 402 (prepayment credits depleted). The
DeepSeek profiles and `qwen-max` are live, so the DeepSeek-only stage is the runnable
configuration until Gemini is topped up.

This is a **suggested** setup. To stage the rollout, edit only the `roles:` block:

- **Stage 1 — DeepSeek only:** point every role at `deepseek-flash` or `deepseek-pro`.
- **Stage 2 — add Gemini:** point `verification` at `gemini-flash`.
- **Stage 3 — add Qwen:** point `devil_advocate` at `qwen-max`.

### Why Qwen is the devil's advocate

The devil's advocate is the one role where a third lineage matters most: it is the only participant not
sharing a training lineage with the synthesiser. It is also low-volume, so it stays cheap. Verification
stays on Gemini because it checks citations and evidence — a different failure mode from challenging
framing. Challenges are structured (claim, counter-evidence, alternative reading) and bounded, and
dissent is recorded rather than voted away.

`qwen-max` calls Alibaba Cloud Model Studio directly, not OpenRouter, using the Singapore
international endpoint: `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`. Use a Model
Studio API key from the Singapore region; keys are region-specific. A workspace-specific domain can
be selected with `DASHSCOPE_BASE_URL` without editing YAML. The profile disables thinking mode;
`qwen3.8-max` enables it by default, and leaving it on roughly triples latency.

### Cost posture

Gemini is used on the free tier, so verification must stay small. Bulk analysis runs on DeepSeek, which
also keeps both Gemini and Qwen off the hot path. The role assignment is the main cost lever in the
project: changing one line in `models.yaml` can move the entire workload to the cheapest model.

---

## Wave 2 — five drivers complete ✅

Every driver passes the shared parity harness: with the same prepared run and `FakeLLM`, the
fake, scripted, LangGraph, CrewAI, OpenHands and Temporal drivers produce identical definitions,
verification rounds and usage, excluding only the driver name and stage timings.

| Driver | Tests | Runtime |
|---|---:|---|
| Fake | covered by parity | offline |
| Scripted | covered by parity | offline |
| LangGraph | 6 | default Python 3.14 |
| CrewAI | 4 | `.venv313`, Python 3.13 |
| OpenHands | 6 | default Python 3.14; fake runtime in tests |
| Temporal | 4 | default Python 3.14; in-memory test server |

- `uv run pytest` → **197 passed, 1 skipped** (the CrewAI module is skipped under 3.14).
- `UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 pytest tests/unit/test_crewai_driver.py`
  → **4 passed**.
- Ruff is clean in both environments.

### P8 — LangGraph driver ✅

- [x] Typed `StudyState` and explicit nodes
- [x] `Command(goto=[Send(...)])` fan-out, one task per pack
- [x] Conditional synthesis ↔ verification loop with revision feedback
- [x] `InMemorySaver` checkpointing and completed-thread resume
- [x] Tests: fan-out, resume, revision, round limit and parity (6 tests)

The graph snapshots per-stage usage in a `finalize` node and re-seeds a ledger for result
assembly, so `build_result` remains the common artefact path. The default checkpointer lives on
the driver instance; cross-process resume needs a shared saver. A mid-run resume records only
the usage of calls made after the resume.

### P9 — CrewAI driver ✅

- [x] Agents, tasks and two crews: analysis, then synthesis/verification
- [x] Deterministic CrewAI LLM adapter that emits one tool call and makes no provider calls
- [x] Async analysis tasks; findings flattened in pack order
- [x] Revision crews up to `max_rounds`
- [x] Tests: parity, revision, invalid rounds, socket guard (4 tests)

CrewAI runs only under Python 3.13 with the `crewai` extra. It starts one thread per async
analysis task, so there is no semaphore cap equivalent to the scripted driver.

### P10 — AG2 driver (retired)

Not pursued as a baseline driver. AG2's strength is genuine agent-to-agent discussion, and it
is already used where that fits: the consultation service (P5) and the final panel (P14).
The baseline pipeline is mostly deterministic fan-out and sequential stages, so an AG2 driver
would duplicate the consultation role and add conversational overhead for little gain. The
baseline is five drivers. See [Drivers](DRIVERS.md).

### P11 — OpenHands driver ✅

- [x] Runtime configuration and live-run notes under `infra/openhands/`
- [x] MCP-only boundary; SQLite is never bind-mounted into the container
- [x] `McpEndpoint` with an ephemeral port and a separate public host for `host.docker.internal`
- [x] Findings collected from the blackboard, then synthesis/verification through `StageOps`
- [x] Tests: fake runtime over real MCP HTTP, corpus probe, malformed payload, parity (6 tests)

**Implementation note (2026-12-07):** the legacy 0.x shell-out runtime was replaced with the
OpenHands 1.66 SDK. `DockerWorkspace` starts
`ghcr.io/openhands/agent-server:1.66.0-python`; the MCP endpoint binds `0.0.0.0` and is
advertised as `host.docker.internal`; the SDK's aggregated usage is imported into the analyst
ledger. Docker Desktop must be running and the image pulled once. No provider key is passed
into the container.

**Live run (2026-12-07):** `ss run --driver openhands --run runs/live-gemini --force` produced a
valid result: 5 findings (one bounded sample per pack), 2 verification rounds with blocking
issues 2 → 0, definition `greek-pneuma-usage-clusters-v1`, 0 unresolved, **$0.0595**. The agent
conversation took 18.3 s; its SDK usage was 40,536 input / 3,727 output tokens and is imported
into the analyst stage. The sample context makes this cheaper and narrower than the full-pack
analyst runs; that difference is recorded rather than hidden.

### P12 — Temporal driver ✅

- [x] Deterministic `StudyWorkflow` with per-pack `analyse_pack` activities
- [x] Activities for analysis, consultation wait, synthesis and verification
- [x] Worker construction and a standalone worker entry point
- [x] Workflow input carries pack IDs; activities load the frozen `packs.json`
- [x] In-memory time-skipping tests and a workflow replay test
- [x] Tests: parity, one finding per pack, revision, replay (4 tests)

The pack-ID input avoids Temporal's argument/blob size limit; sending the five full packs
(~4 MB) failed at `start_workflow` with `Blob data size exceeds limit`. Activities load the
frozen packs from the run directory instead. Workflow IDs include a short unique suffix so a
re-run cannot collide with an earlier execution.

**Live run (2026-12-07):** 7 calls, 1 verification round, 556,979 input / 86,042 output
tokens, **$0.3176**, wall 158.6 s, definition `spirit-v1-radial-definition`; valid. The
pack-ID workflow input keeps the start request under Temporal's blob-size limit. Activities
retry up to three times; because blackboard entry IDs are deterministic, a retry after a
successful write but a lost response can collide. Idempotent blackboard writes remain a P13
hardening item.

---

## Outstanding phases

Wave 3 is **P13**, which first proves parity on the fake LLM and then runs a small number of
real studies. Wave 4 is **P14**, the panel, thesis and audit.

### P13 — Comparison and consultation experiment (in progress)

- [x] Implement `report/compare.py` and `ss compare`
- [x] Implement `scripts/run_all.ps1`
- [x] Compact the analyst prompt: compact field projection + UTF-8 instead of `\uXXXX`
- [x] Validate the compact prompt with a live analyst call (91,289 input tokens, ~$0.040)
- [x] Run one live scripted study with DeepSeek-only roles; valid result
- [x] Run a one-run live smoke matrix for all five drivers; all results valid
- [x] Run 5 drivers × 3 runs with `--consult off`; 15/15 valid, total cost $4.50
- [x] Report medians and spread; freeze spec and packs by hash (offline matrix)
- [ ] Run a separate `--consult on` experiment
- [x] Write the comparison report for the offline matrix and the live matrix

| Offline driver | Median wall (s) | Spread (s) | Calls | Input tokens | Median rounds | Content hash |
|---|---:|---:|---:|---:|---:|---|
| scripted | 0.035 | 0.035–0.036 | 7 | 222,585 | 1 | `713963950859` |
| langgraph | 0.035 | 0.033–0.037 | 7 | 222,585 | 1 | `713963950859` |
| crewai | 0.370 | 0.367–0.374 | 7 | 222,585 | 1 | `713963950859` |

Fake LLM, three repetitions, same spec and packs, after prompt compaction. All nine runs
share one research-content hash. The fake LLM returns instantly, so these numbers isolate
orchestration overhead: CrewAI carries about 10× the wall-time overhead of plain asyncio,
while LangGraph is close to it. Input tokens fell from 1,034,911 to 222,585.

### First live study (2026-12-07)

Scripted driver, DeepSeek-only roles because Gemini returns HTTP 402: analysts
`deepseek-flash`, synthesis `deepseek-pro`, verification `deepseek-flash`. Two rounds.

| Measure | Value |
|---|---:|
| Calls | 9 (5 analyst, 2 synthesis, 2 verification) |
| Wall | 325 s |
| Input tokens | 592,882 |
| Output tokens | 135,291 |
| Cost | $0.414 |
| Findings / questions | 50 / 24 |
| Definition | `spirit-v1-biblical-usage-clusters` |
| Supporting findings / occurrences | 42 / 44 |
| Verification blocking issues | 3 → 0 |
| Result | valid (`ss assemble`) |

The verifier raised three blocking issues in round one; the revised definition passed round
two with none. The 24 unresolved items are open analyst questions because consultation was
off. This is one study, not the comparison matrix.

### Live matrix (three repetitions, 2026-12-07)

| Driver | Runs | Median wall (s) | Spread (s) | Calls | Input tokens | Output tokens | Cost (USD) | Rounds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| crewai | 3 | 265.3 | 240.6–298.2 | 9.0 | 573,324 | 105,482 | $0.3800 | 1.0 |
| langgraph | 3 | 197.5 | 194.9–209.0 | 7.0 | 563,788 | 90,224 | $0.3383 | 1.0 |
| openhands | 3 | 154.6 | 149.8–186.9 | 5.0 | 54,422 | 12,165 | $0.0627 | 2.0 |
| scripted | 3 | 225.2 | 222.3–235.7 | 7.0 | 565,695 | 86,117 | $0.3427 | 1.0 |
| temporal | 3 | 158.6 | 151.7–265.4 | 7.0 | 571,608 | 90,027 | $0.3347 | 1.0 |

All 15 results pass `ss assemble`; total matrix cost **$4.50**. Live content hashes differ
because sampling changes the definitions, so the live matrix reports medians and spread; the
offline fake-LLM matrix is the exact-parity gate.

**What orchestration changed:** LangGraph is the quickest full-context driver with the
tightest spread; scripted is stable around 225 s; Temporal is competitive but has a long tail;
CrewAI is slowest and most variable (9 calls in two of three runs). OpenHands is fastest and
cheapest because it receives one bounded sample per pack and writes one finding per pack, so
its numbers are not like-for-like with the full-context drivers.

**Exit achieved:** cross-driver table with medians and variance; a clear answer to "what did
orchestration change?" The remaining P13 item is the separate consultation experiment.

---

### P14 — Role configuration, panel and thesis

- [x] Load `roles:` from `models.yaml` for the consultation panel, final panel and writer
- [ ] Stage 1: DeepSeek only — run every driver, validate parity, measure real token use
- [ ] Stage 2: enable Gemini verification within free-tier limits
- [ ] Stage 3: enable Qwen as devil's advocate and panel challenger
- [x] Implement the final panel (`ss panel`, AG2 across the configured panel families)
- [x] Implement the thesis writer (`ss thesis`; every claim carries recorded references)
- [x] Implement the document audit (`ss audit`: result, panel and thesis traceability)
- [ ] Optional: role-sensitivity Latin square on one or two drivers
- [x] Record dissent in the final document and the panel review

**Exit:** changing the role setup requires only a `models.yaml` edit; the thesis document has traceable
claims and a dissent appendix. The staged live rollouts (DeepSeek only, Gemini, Qwen) remain runtime
checks rather than code changes.

### Hardening and observability ✅

- [x] Idempotent blackboard writes: a retried activity returns the existing entry when the payload
  matches, and rejects a conflicting payload.
- [x] Consultation provenance: every consultation records `panel_runner` (`fake`, `ag2`, `human`), shown
  in the review page.
- [x] Project-root-relative run paths: `--run runs/compare/...` resolves correctly from any working
  directory.
- [x] Live tracing: `ss run --trace` streams model deltas and stage events to `runs/<id>/events.jsonl`;
  `ss watch --run <id>` follows the same log from another terminal.
- [x] Final-panel and thesis provenance: `panel.json` and `thesis.json` record roles, usage and every
  claim reference.
- [ ] OpenHands SDK agent conversation is not merged into the event stream yet; its synthesis and
  verification calls are.
- [ ] Temporal activities do not attach the event sink yet; watch the blackboard and `result.json`.

---

## Cross-cutting rules

- **Corpus gate:** OT 389 / NT amalgam 385 / SBLGNT 377 / variant-only 2. Any change that moves these fails loudly.
- **Selection:** by Strong's base number, never by the G/H sense letter.
- **Context:** clause units, balanced expansion, 120-token floor, 600 cap, ±1 chapter, never across a book.
- **Absence:** no claim without witness coverage.
- **Editorial anchoring:** blind clustering first; Strong's letters are never evidence.
- **Licences:** derived corpus is CC BY-NC-SA; raw files are never redistributed.
- **Fair comparison:** model ensemble held constant across drivers; role assignments live in `models.yaml`; `--consult off` for baselines.
- **Budget:** providers are the primary authority; local caps in `budget/ledger.py` are optional. A quota refusal is raised as `ProviderRefusedError`, exits with code 2, and leaves the blackboard intact. Pack "tokens" are original-language tokens, not prompt tokens; a live analyst prompt is currently about 25× the pack budget, so cost estimates must come from `usage`, never `pack.token_count`.
- **Commits:** do not stage or commit without explicit permission.

## Definition of done

1. All five drivers produce schema-valid `StudyResult` artifacts from the same prepared run.
2. `ss audit` passes: no claim rests on `editor_sense_hint`; no absence claim lacks coverage.
3. The comparison report shows medians and spread over three runs per driver.
4. The consultation experiment answers whether debate changed any definition.
5. `uv run pytest` and `uv run ruff check .` are clean.
