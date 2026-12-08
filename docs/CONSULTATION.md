# Consultation panel

The consultation panel is the project's **second-opinion channel**. An analyst can raise a
question that its own pack does not settle; the consultation service debates it with a small,
bounded panel and writes the answer back to the blackboard. Synthesis then reads the answer
like any other blackboard entry.

It is **not**:

- independent verification — that is the verifier's job, in a fresh context on a different
  model family;
- a permanent panel that talks continuously;
- a vote that erases dissent;
- a merge of the five drivers' results.

## Who answers

| Situation | Who answers | What happens |
|---|---|---|
| Consultation on, question is eligible | The consultation panel | Bounded AG2 group chat; a `Consultation` entry is written back |
| Consultation off (five-driver baseline) | The synthesiser | Resolves the question from existing evidence, or records it as unresolved |
| Human intervention | A person | `ss ask` or the review UI writes a decision to the blackboard |

The **asking analyst does not receive a private reply**. It writes the `Question` and keeps
working. The answer becomes available to synthesis and later stages through the blackboard.
That is deliberate: it keeps provenance, auditability and replay.

## Panel composition

The suggested setup comes from `src/spirit_study/config/models.yaml`. Changing a role is a
YAML edit, not a code change.

| Participant | Suggested profile | Contribution |
|---|---|---|
| Evidence check | `gemini-flash` | A different family from the synthesiser; checks the cited evidence and the question's framing |
| Synthesis-family view | `deepseek-pro` | Grounds the answer in how the final definition will be written |
| Devil's advocate | `qwen-max` | The third lineage; challenges the framing and offers an alternative reading |
| Moderator | Consultation service | Runs the bounded chat, records the transcript and writes the entry |

The panel is deliberately heterogeneous, but it is still a **second opinion**, not an
independent audit. The independent check remains the verifier.

## Escalation policy

Not every question goes to the panel. The policy escalates only when at least one of these is
true:

- `complexity: high`;
- `confidence: low`;
- analysts disagree about the same evidence.

Everything else is left for synthesis to resolve from the findings. The service is also
bounded by a maximum number of questions per run, maximum turns per consultation, and a token
budget per consultation.

## Question lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: analyst writes a Question
    Open --> Investigating: service claims it (lease)
    Investigating --> Open: lease expires or worker releases
    Investigating --> Resolved: Consultation written back
    Investigating --> Abandoned: deadline passed with no answer
    Open --> Resolved: synthesiser answers from evidence
    Open --> Abandoned: duplicate or out of scope
    Resolved --> [*]
    Abandoned --> [*]
```

A lease prevents two workers from investigating the same question. If the service crashes, the
lease expires and the question returns to `open` rather than being lost. An unresolved
question is recorded explicitly; it is never silently dropped.

## Sequence

```mermaid
sequenceDiagram
    autonumber
    participant A as Analyst
    participant BB as Blackboard
    participant CS as Consultation service<br/>(sidecar)
    participant G as Gemini Flash
    participant D as DeepSeek Pro
    participant Q as Qwen<br/>devil's advocate
    participant S as Synthesiser
    participant H as Human

    A->>BB: add Question<br/>(complexity, why it matters, evidence)
    Note over CS: service is idle and polling the board
    CS->>BB: find an open Question
    CS->>BB: claim with a lease<br/>(status = investigating)

    alt consultation enabled and the question is eligible
        par bounded group chat
            CS->>G: question + evidence
        and
            CS->>D: question + evidence
        and
            CS->>Q: challenge the framing
        end
        CS->>BB: add Consultation<br/>(participants, profiles, transcript,<br/>conclusion, confidence, dissent)
        CS->>BB: resolve Question
    else consultation disabled or not eligible
        S->>BB: read the open Question
        S->>BB: resolve from evidence,<br/>or record it as unresolved
    end

    S->>BB: read findings + resolved Consultations
    S->>S: synthesise the definition

    opt human override
        H->>BB: add Decision / resolve Question
    end
```

## Async behaviour

The service runs **alongside** the driver only when consultation is enabled:

```powershell
# Raise a question
uv run ss ask --run <id> --question "Is this usage breath or spirit?" `
  --complexity high --why "Ambiguous usage in the vision" `
  --evidence "hebrew_ot:Ezk.37.9#04:L"

# Answer one manually
uv run ss ask --run <id> --answer-entry question:<id> `
  --conclusion "The context supports the spirit reading." --confidence high

# Offline panel (no network)
uv run ss consult serve --run <id> --runner fake

# AG2 Classic panel (Python 3.13 + optional extra)
uv run --python 3.13 --extra ag2 ss consult serve --run <id> --runner ag2

# Synthesis waits up to 30 seconds for outstanding questions
uv run ss run --driver fake --run <id> --consult --consult-deadline 30
```

It is a sidecar, not a stage inside the driver. It is idle most of the time, claims a question
only when one appears, and writes the result back. Analysts and synthesis are not blocked by
it. Synthesis waits for outstanding consultations only up to a **deadline**, then records
whatever is still unresolved and proceeds.

Default bounds: **5 questions per run, 6 turns, 4,000 tokens per consultation, and a 120-second
lease**. The CLI exposes `--max-questions`, `--max-turns`, `--max-tokens`, `--lease-seconds`,
`--max-seconds` and `--idle-seconds`.

The five-driver baseline runs with `--consult off`. Consultation is a separate experiment
because it is asynchronous and non-deterministic; mixing it into the baseline would confound
the comparison.

## Provenance and dissent

A `Consultation` entry records:

- the question ID;
- participants and their model profiles;
- the transcript;
- the conclusion;
- a confidence level;
- dissent, if any.

The synthesiser must either use the conclusion or explain why it did not. The verifier can
audit the cited consultation like any other evidence. Dissent is recorded rather than voted
away.

## Viewing a consultation

`ss findings` prints the question, conclusion, participants, confidence, dissent and the full
transcript for every consultation entry. The HTML review page has a **Consultation panel** tab with the
same data, filterable by run, pack, status and complexity:

```powershell
uv run ss findings --run runs/test-consult
uv run ss ui --run runs/test-consult
```

A baseline run with `--consult off` shows its questions with no answer and explains why. A run
processed by `ss consult serve`, or the separate `--consult on` experiment, shows the AG2 debate
speaker by speaker.

Every consultation records its `panel_runner` (`fake`, `ag2` or `human`). The review page shows it as
a badge, so an offline fixture transcript cannot be mistaken for a live AG2 debate.

## Final panel

After verification, `ss panel` runs a **separate** cross-family review of the validated definition. It
uses the `panel` list in `models.yaml`, plus `devil_advocate`, and writes `panel.json` with the
transcript, verdict (`accept`, `accept_with_concerns`, `revise` or `reject`), confidence, concerns and
dissent.

```powershell
uv run ss panel --run runs/<id> --runner fake
UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 --extra ag2 `
  ss panel --run runs/<id> --runner ag2
```

This is not a sixth driver and it does not alter `result.json`. It is the research review step used by
the thesis writer and the audit.

## Worked example

An analyst examining Ezekiel 37 sees the lexeme used in a vision of dry bones and is unsure
whether the usage is best treated as "breath" or "spirit". It writes a question with
`complexity: high` and the relevant occurrence IDs.

The policy escalates it. The consultation service claims the question, runs the bounded
debate, and writes back a conclusion with a confidence level. Synthesis reads the conclusion
alongside the other findings, and the definition either cites it or explains why it was not
used.

## Current status

P5 is implemented:

- `consult/policy.py` — escalation rules and bounds;
- `consult/service.py` — claim, run, write back, lease expiry and deadline waiting;
- `consult/fake_panel.py` — deterministic offline panel;
- `consult/ag2_panel.py` — AG2 Classic group chat behind the optional `ag2` extra;
- `ss ask` — human question or answer;
- `ss consult serve --run <id>` — the sidecar;
- `Definition.supporting_consultations` — synthesis can cite a consultation, and
  `ss assemble` rejects a citation that is not on the blackboard.

AG2 Classic is installed as an optional extra and requires Python 3.13:

```powershell
uv run --python 3.13 --extra ag2 ss consult serve --run <id> --runner ag2
```

The offline fake panel is exercised end to end: a question is raised, the panel writes a
`Consultation`, synthesis cites it in `supporting_consultations`, and `ss assemble` validates
the result. A live AG2 panel smoke test passed under Python 3.13: Gemini Flash, DeepSeek Pro
and Qwen produced three turns, a medium-confidence conclusion and recorded dissent.

As of 2026-12-06 Gemini returns HTTP 402 (prepayment credits depleted). A live AG2 panel needs
a top-up or a temporary panel-profile change; `--runner fake` remains available.

Keep the token budget generous. DeepSeek Pro spends tokens on reasoning, so a very small
`--max-tokens` can leave its visible content empty; the default 4,000 is comfortable.

If no service is running, questions stay `open`. `ss run --consult --consult-deadline <seconds>`
waits for them and records any that remain unresolved in `result.unresolved_disputes`; synthesis
then proceeds without them. The default is `--no-consult`.
