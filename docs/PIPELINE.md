# Pipeline and concurrency

## In simple terms

- **One run is one complete study.** A run picks **one** driver, hands it the frozen packs,
  and that driver performs stages 2–4 end to end: every pack is analysed, all findings go to
  the blackboard, one synthesis is written, and verification red-teams it.
- **The five drivers are alternatives, not collaborators.** LangGraph, the scripted baseline,
  CrewAI, OpenHands and Temporal each do the *same* work in a different control-flow style.
  They are not five analysts dividing the corpus between them. AG2 is not a baseline driver;
  it is the shared consultation service.
- **We compare, we do not merge.** The five runs are compared on cost, latency, reliability,
  resumability and artifact parity. Merging their findings would double-count the same
  evidence and make the comparison meaningless.
- **Within a run, the models cooperate.** DeepSeek does the bulk analysis, DeepSeek Pro
  synthesises, Gemini verifies from a fresh context, and Qwen challenges the framing. The
  model ensemble is held constant across drivers, so a difference is attributable to
  orchestration rather than to the model.
- **Concurrency is local.** Analyst packs run in parallel; synthesis and verification are
  sequential because each depends on the previous result. Consultation is an optional,
  bounded, asynchronous second-opinion channel and is switched off for the five-driver
  baseline.

## Roles in one run

These are the suggested assignments in
`src/spirit_study/config/models.yaml`. They are read at run time; changing a role is a YAML
edit, not a code change.

| Role | Suggested model | Stage | What it does | What it must not do |
|---|---|---|---|---|
| **Analyst** | `deepseek-flash` | 2, inside the driver | Reads one pack's passages and witness coverage; writes structured `Finding` entries; may raise a `Question` | Cite `editor_sense_hint` as evidence, or write outside its pack |
| **Synthesiser** | `deepseek-pro` | 3, inside the driver | Reads all findings and resolved consultations; proposes candidate `Definition`s | Invent evidence, or ignore recorded dissent |
| **Verifier** | `gemini-flash` | 4, inside the driver | Fresh-context red team on a different model family; resolves every citation and absence claim; accepts or returns defects | Rewrite the definition itself, or verify on the same family as synthesis |
| **Devil's advocate** | `qwen-max` | Consultation (3.5, optional) and final panel | Challenges the framing with a claim, counter-evidence and an alternative reading; records dissent | Vote away dissent, or do bulk analysis |
| **Consultation panel** | `gemini-flash`, `deepseek-pro`, `qwen-max` | 3.5, optional and asynchronous | Bounded AG2 group chat on escalated questions; writes a `Consultation` entry | Run during the baseline comparison, or exceed its turn and token bound |
| **Final panel** | `deepseek-pro`, `gemini-flash`, `qwen-max` | After the driver, via `ss panel` | Cross-family discussion of the validated definition and remaining disagreements | Add evidence that is not already on the blackboard |
| **Thesis writer** | `deepseek-pro` | After the panel, via `ss thesis` | Writes the final document from agreed definitions and evidence references | Introduce a claim that is not traceable to a finding or definition |
| **Retrieval** | Python only | 0–1 | Fetches, aligns, computes coverage and packs; no LLM | Make a judgement about meaning |
| **Assembler / audit** | Python only | After the driver | Validates `result.json`; rejects claims resting on editorial labels or absence claims without coverage | Fill in missing evidence |

The **driver itself is not a model**. It is the control-flow layer that decides when and how
the analyst, synthesiser and verifier calls happen. The driver does not add an opinion; it
adds scheduling, retries, checkpointing and observability.

The final panel and thesis writer run after the driver, in the spine: `ss panel`, then `ss thesis`,
then `ss audit`. They are not part of the driver's control flow and do not change the parity comparison. The
five-driver baseline itself uses analysts, one synthesiser and one verifier, with consultation
switched off. Per-driver details are in [Drivers](DRIVERS.md).

## Frozen inputs

Before a driver starts, `ss prepare-run` freezes the specification, packs and prompt
templates, records their hashes in `run.json`, and creates an empty per-run blackboard. The
driver only controls stages 2–4; it cannot change the inputs.

`ss run --driver fake` exercises this whole path offline. The fake driver makes no network
calls, writes every analyst finding to the blackboard, and produces a valid `result.json`.
See [Offline run](OFFLINE_RUN.md) for the file layout, blackboard leases and MCP tools.

The optional consultation sidecar is described in
[Consultation panel](CONSULTATION.md): who answers a question, how the panel is composed,
and why it is switched off for the five-driver baseline.

## Sequence diagram

```mermaid
sequenceDiagram
    autonumber
    actor H as Human
    participant CLI as ss CLI
    participant SP as Spine<br/>(retrieval + contracts)
    participant DB as SQLite<br/>(corpus + blackboard)
    participant D as Driver<br/>(one of five)
    participant A as Analyst pool
    participant M as Model APIs<br/>(DeepSeek, Gemini, Qwen)
    participant C as Consultation service<br/>(AG2, optional)
    participant S as Synthesiser
    participant V as Verifier

    rect rgb(235, 245, 255)
    Note over H,DB: Stages 0-1 - deterministic preparation, no LLM
    H->>CLI: ss scope / approve LexemeSpec
    CLI->>DB: freeze spec content hash
    H->>CLI: ss fetch && ss build-db && ss macula && ss web
    CLI->>DB: base tokens, clause trees, WEB verses
    H->>CLI: ss contexts && ss editions && ss versification
    CLI->>DB: passages, packs, edition readings, org↔eng map
    H->>CLI: ss witnesses
    CLI->>DB: witness verses, coverage, alignments
    CLI->>SP: prepare-run
    SP->>DB: read occurrences, passages, packs, prompts
    SP->>SP: render prompts, hash inputs, freeze run directory
    end

    rect rgb(240, 255, 240)
    Note over H,V: Stages 2-4 - the orchestrated part
    H->>CLI: ss run --driver <name> --run <id>
    CLI->>D: DriverContext<br/>(run_dir, spec, store, llm, ops, budget, prompts, blackboard)

    par Analyst fan-out, bounded by a semaphore
        D->>A: dispatch pack 1
        A->>DB: read passages and witness coverage
        A->>M: analyst call
        M-->>A: Finding JSON
        A->>DB: write Finding (leased blackboard entry)
    and
        D->>A: dispatch pack 2
        A->>DB: read passages and witness coverage
        A->>M: analyst call
        M-->>A: Finding JSON
        A->>DB: write Finding
    and
        D->>A: dispatch pack N
        A->>DB: read passages and witness coverage
        A->>M: analyst call
        M-->>A: Finding JSON
        A->>DB: write Finding
    end

    opt An analyst raised a question and consultation is enabled
        C->>DB: poll open Question entries
        par Bounded group chat
            C->>M: Gemini Flash
        and
            C->>M: DeepSeek Pro
        and
            C->>M: Qwen devil's advocate
        end
        C->>DB: write Consultation entry<br/>(participants, transcript, conclusion)
    end

    D->>S: all packs complete (or pack deadline reached)
    S->>DB: read Findings and resolved Consultations
    S->>M: synthesis call
    M-->>S: candidate Definition

    loop 2-3 verification rounds
        S->>V: candidate Definition + evidence references
        V->>DB: resolve every citation and coverage claim
        V->>M: verification call (different model family)
        M-->>V: Verification JSON
        alt accepted
            V-->>S: no defects
        else defects found
            V-->>S: defects and missing evidence
            S->>M: revise Definition
        end
    end

    S->>DB: write final Definition
    D-->>CLI: StudyResult
    CLI->>CLI: ss assemble - validate result.json
    end

    H->>CLI: ss audit / review
```

## Concurrency rules

| Work | Runs concurrently with | Bound | Why it is safe |
|---|---|---|---|
| Analyst packs | Other analyst packs | Semaphore / rate-limit budget | Packs are independent and read-only; results are keyed by pack ID |
| Consultation service | Analysts, synthesis | Max questions, turns and tokens per consultation | Writes only `Consultation` entries; synthesis waits to a deadline |
| Synthesis | Nothing (it depends on all findings) | One call per round | It reads the joined blackboard state |
| Verification | Synthesis is paused | 2-3 rounds | It needs the candidate definition to exist |
| Drivers | Nothing | One driver per run | Comparison is across runs, not within one |

Determinism notes:

- Analysts are independent, so only their **wall-clock ordering** is nondeterministic.
  Results are sorted by pack ID before synthesis.
- Consultation is switched **off** for the five-driver baseline (`--consult off`); it is a
  separate experiment.
- Concurrency reduces wall-clock time, not token cost. It also does not change the artefact
  schema.

## Driver idioms

The spine is identical in every run; only the control flow differs.

| Driver | Analyst fan-out | Synthesis ↔ verification loop |
|---|---|---|
| Scripted | `asyncio.gather` + `Semaphore` | plain `while` loop |
| LangGraph | `Send` fan-out in a typed graph | conditional edges + checkpointing |
| CrewAI | async tasks in a crew | sequential task chain |
| OpenHands | delegated sub-sessions over MCP | agent loop in the sandbox |
| Temporal | activity fan-out | workflow loop with durable activities |

AG2 is not in this table because it is not a baseline driver. It is the optional consultation
sidecar and the final panel; see [Drivers](DRIVERS.md).

## Across runs

```mermaid
flowchart LR
    P[Prepared run<br/>frozen inputs] --> S[scripted]
    P --> L[LangGraph]
    P --> C[CrewAI]
    P --> O[OpenHands]
    P --> T[Temporal]
    S --> R[Compare<br/>medians + spread]
    L --> R
    C --> R
    O --> R
    T --> R
```

Each driver consumes the same prepared run directory. The comparison holds the corpus,
packs, prompts and model ensemble constant, so a difference is attributable to the
orchestration layer rather than to the data or the model.
