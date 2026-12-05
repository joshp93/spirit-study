# Spirit Study — Remaining Work

**Status:** P0 and P1 complete. Everything below is outstanding.

**Plan of record:** `C:\Users\Joshu\.claude\plans\dreamy-mapping-tide.md`

---

## Where the project is now

- **P0** — project skeleton, config, model profiles, Pydantic contracts, CLI, tests.
- **P1** — STEPBible download, TAHOT/TAGNT parsers, SQLite corpus, count gate.

Verified corpus gate:

| Measure | Expected | Actual |
|---|---:|---:|
| OT tokens (H7307 + H7308) | 389 | 389 |
| NT amalgam tokens (G4151) | 385 | 385 |
| NT in SBLGNT | 377 | 377 |
| Variant-only readings | 2 | 2 |

Working commands:

```powershell
uv run ss fetch
uv run ss build-db
uv run ss counts
uv run pytest
uv run ruff check .
```

---

## Outstanding phases

### H0 — Host setup (user-run, elevated)

Required by **Temporal and OpenHands** only. The other four drivers do not need Docker.

- [ ] `wsl --install` in an Administrator terminal; reboot
- [ ] `wsl --update`; `wsl --set-default-version 2`; confirm `wsl -l -v` shows `VERSION 2`
- [ ] `winget install -e --id Docker.DockerDesktop`; enable **WSL 2 based engine**
- [ ] Verify `docker run --rm hello-world`
- [ ] Add `GEMINI_API_KEY` to `.env` (no key is currently set)
- [ ] `docker compose up -d` from `infra/temporal/`

**Exit:** `hello-world` succeeds and the Temporal UI is reachable on `:8080`.

---

### P2 — Macula clauses, context windows, packing

The context requirement depends on this phase.

- [ ] Download and ingest Macula Hebrew and Greek (CC BY 4.0)
- [ ] Add `clause`, `sentence`, and token-to-clause tables to the schema
- [ ] Implement `context/clauses.py`: occurrence clause → sentence → expand adjacent sentences until `min_context_tokens` → stop at `max_context_tokens`
- [ ] Never cross a book boundary; verse and chapter numbers are not boundaries
- [ ] Fallback to a ±3-verse window when Macula has no node, tagged `context_source: fallback`
- [ ] Deduplicate clause ranges into a `passage` table shared by adjacent occurrences
- [ ] Implement `context/packing.py`: deterministic analyst packs under a token budget
- [ ] Add `ss contexts --run <id>`
- [ ] Tests: clause expansion, boundary clipping, fallback, deduplication

**Exit:** every occurrence has a clause window; no window drops its containing token; fallback rate is reported.

---

### P3 — Editions, witnesses, DSS, alignment, coverage

- [ ] Reconstruct per-word edition readings from TAGNT (filter membership, apply `»`/`«` displacement)
- [ ] Ingest CNTR early witnesses (~130 MSS to AD 400)
- [ ] Ingest Codex Sinaiticus and Codex Vaticanus
- [ ] Ingest ETCBC DSS (Text-Fabric, CC BY-NC 4.0)
- [ ] Implement `text/alignment.py`: deterministic sequence alignment to base tokens with a confidence score
- [ ] Exclude low-confidence alignments and log them; never silently keep them
- [ ] Build per-witness coverage tables (book/chapter/verse presence)
- [ ] Flag variant-sensitive verses (Mark 16:9–20, John 7:53–8:11, 1 John 5:7, etc.)
- [ ] Record licence and attribution per source; write `NOTICE`
- [ ] Add `ss witnesses --run <id>` and `ss coverage --run <id>`
- [ ] Tests: alignment confidence, coverage accounting, lacuna ≠ absence

**Exit:** alignment confidence histogram produced; low-confidence rows excluded; coverage table available; absence claims require coverage.

---

### P4 — Contracts, prompts, blackboard, MCP server, fake driver

- [ ] Finalise contracts: `Passage`, `Reading`, `Coverage`, `BlackboardEntry`, `AnalystInput`
- [ ] Prompt registry with rendered prompts and content hashes
- [ ] Blackboard store with `kind`, `status`, `owner`, `lease_expires_at`
- [ ] Lease expiry returns entries to `open`
- [ ] MCP server exposing corpus queries and blackboard read/write
- [ ] `pipeline/fake.py`: deterministic canned LLM for offline runs
- [ ] Implement `ss prepare-run` and `ss run --driver fake`
- [ ] Tests: blackboard leases, prompt hashes, fake-run determinism

**Exit:** a complete offline run with zero network calls; every finding is a blackboard entry.

---

### P5 — AG2 consultation service

- [ ] Implement `consult/policy.py`: escalate only `complexity: high`, `confidence: low`, or analyst disagreement
- [ ] Implement `consult/service.py`: AG2 group chat with Gemini Flash, DeepSeek Pro, and a devil's advocate
- [ ] Poll open `Question` entries; bound turns and tokens per consultation
- [ ] Write `Consultation` entries back to the blackboard with participants and model profiles
- [ ] Add `ss ask` and `ss consult serve --run <id>`
- [ ] Synthesis waits for outstanding consultations to a deadline, then records unresolved ones
- [ ] Tests: question lifecycle, bounded turns, provenance recorded

**Exit:** a question is raised, debated, written back, and cited by synthesis.

---

### P6 — Metering proxy and capability probe

- [ ] Implement `budget/proxy.py`: forward OpenAI-compatible requests, parse `usage`, enforce per-stage caps, strip `[1m]`
- [ ] Implement `budget/ledger.py` and `budget/metered.py`
- [ ] Implement `budget/probe.py`: messages endpoint, model-id suffix, tool call, JSON mode, seed, streaming
- [ ] Add `ss probe --all`
- [ ] Tests: budget arithmetic, `[1m]` never reaches a request body, cap enforcement

**Exit:** capability matrix written for every profile × driver pair; one live one-token call succeeds per profile.

---

### P7 — Scripted driver (baseline)

- [ ] Implement `drivers/scripted_driver/runner.py` using `asyncio.gather` and a semaphore
- [ ] Implement the synthesis ↔ verification loop with plain code
- [ ] Wire `ss run --driver scripted`
- [ ] Assemble `result.json` and validate it
- [ ] Tests: driver parity against the fake driver

**Exit:** first real end-to-end study; every citation resolves.

---

### P8 — LangGraph driver

- [ ] Typed state and explicit nodes
- [ ] `Send` fan-out for analysts
- [ ] Conditional loop for synthesis ↔ verification
- [ ] Checkpointing
- [ ] Tests: resume from checkpoint; artifact parity

**Exit:** same artifacts as the scripted driver.

---

### P9 — CrewAI driver

- [ ] Agents, tasks, and crew definition
- [ ] Run under Python 3.13 (`uv run --python 3.13 --extra crewai`)
- [ ] Tests: artifact parity

**Exit:** same artifacts; lockfile enforces 3.13 for this driver.

---

### P10 — AG2 driver

- [ ] Heterogeneous multi-model group chat
- [ ] Reuse the blackboard as the source of truth
- [ ] Tests: artifact parity

**Exit:** same artifacts; direct multi-model conversation demonstrated.

---

### P11 — OpenHands driver

- [ ] Runtime configuration under `infra/openhands/`
- [ ] Headless session with the MCP server reachable via `host.docker.internal`
- [ ] Never bind-mount SQLite into the container
- [ ] Collect findings from the blackboard and assemble `result.json`
- [ ] Tests: container reaches MCP; artifact parity

**Exit:** the containerised agent reads the corpus, posts a finding, and produces the same artifact shape.

---

### P12 — Temporal driver

- [ ] Workflow code with deterministic orchestration
- [ ] Activities for analyst, synthesis, and verification stages
- [ ] Worker process and `infra/temporal/docker-compose.yml`
- [ ] Tests: kill the worker mid-run and resume

**Exit:** the workflow resumes from the last completed activity and produces the same artifacts.

---

### P13 — Comparison and consultation experiment

- [ ] Implement `report/compare.py`
- [ ] Implement `scripts/run_all.ps1`
- [ ] Run 6 drivers × 3 runs with `--consult off`
- [ ] Report medians and spread; freeze spec and packs by hash
- [ ] Run a separate `--consult on` experiment
- [ ] Write the comparison report

**Exit:** cross-driver table with medians and variance; a clear answer to "what did orchestration change?"

---

## Cross-cutting rules

- **Corpus gate:** OT 389 / NT amalgam 385 / SBLGNT 377 / variant-only 2. Any change that moves these fails loudly.
- **Selection:** by Strong's base number, never by the G/H sense letter.
- **Context:** Macula clause boundaries; fallback rate is measured.
- **Absence:** no claim without witness coverage.
- **Editorial anchoring:** blind clustering first; Strong's letters are never evidence.
- **Licences:** derived corpus is CC BY-NC-SA; raw files are never redistributed.
- **Fair comparison:** model ensemble held constant across drivers; `--consult off` for baselines.
- **Commits:** do not stage or commit without explicit permission.

## Definition of done

1. All six drivers produce schema-valid `StudyResult` artifacts from the same prepared run.
2. `ss audit` passes: no claim rests on `editor_sense_hint`; no absence claim lacks coverage.
3. The comparison report shows medians and spread over three runs per driver.
4. The consultation experiment answers whether debate changed any definition.
5. `uv run pytest` and `uv run ruff check .` are clean.
