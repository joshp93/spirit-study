# Spirit Study

A multi-framework orchestration study of the biblical lexeme "spirit" — Hebrew רוּחַ (*ruach*,
H7307), Aramaic רוּחַ (H7308), and Greek πνεῦμα (*pneuma*, G4151).

## Goals

### 1. Learn orchestration

The pipeline is built once. Retrieval (stages 0–1) and the shared contracts, blackboard, prompts and
budget accounting form a framework-agnostic **spine**. Analysis, synthesis and verification (stages 2–4)
are the part that gets orchestrated.

Five **drivers** implement that control flow:

- LangGraph
- a plain asyncio script
- CrewAI
- OpenHands
- Temporal

**A driver is not a stage.** Each run uses exactly one driver to execute stages 2–4. The drivers are
alternatives, not components that run alongside each other in a single pipeline. The same prepared
inputs are run through each driver, and the resulting artifacts, cost and latency are compared. Holding
the inputs and the model ensemble constant is what makes a difference attributable to orchestration
rather than to the model.

There are two separate axes here, and they are easy to conflate:

- **Within a run, model families cooperate.** DeepSeek Flash handles bulk analysis, DeepSeek Pro
  synthesises, Gemini verifies, and an optional consultation channel can be used.
- **Across runs, drivers are compared.** Each driver runs the same pipeline independently and the
  results are compared.

**AG2 is deliberately not one of the five drivers.** It is a conversational multi-agent framework,
and its natural home here is the **consultation service** and the final panel, where a real debate
takes place. Using it as a baseline driver would duplicate that role for little gain. The channel is
switched off for the baseline comparison and on for a separate experiment. See
[Drivers](DRIVERS.md) for the reasoning and the per-driver design.

### 2. Study how "spirit" is actually used

The research goal is to examine every occurrence of the lexeme behind the English word "spirit" in the
original-language texts, and to ask:

- **What usage clusters emerge from the texts themselves?** Not from a lexicon's sense divisions, and
  not from Strong's editorial labels.
- **Is there an "emergent biblical definition"?** A pattern the authors appear to share but never state
  as a definition.
- **How does it compare with established tradition?** The G/H/I/J editorial subdivisions, the
  lexicographic tradition, and the English translation tradition.
- **How does it compare with non-biblical usage of the same words in roughly the same period?**
  Second Temple Hebrew and Aramaic, Koine Greek, and the Septuagint.

A note on "original": we do not possess the autographs. "Original-language text" here means the earliest
available witnesses and critical editions — the Leningrad Codex for Hebrew, the SBLGNT for Greek — not
a hypothetical autograph. The project records which edition or witness a reading comes from.

**Strong's is an index, not a definition.** The editorial disambiguation letters — G = spirit,
H = breath/wind, I = side, J = temper — are recorded and displayed, but treated as one opinion among
several. Sense clusters are induced blind and only then compared with the editorial split. The audit
rejects any definition that rests on an editorial label as evidence.

The non-biblical corpora are **not ingested yet**. The current phase covers the biblical texts and the
English translation tradition; the [roadmap](ROADMAP.md) records the rest.

### 3. Test whether AI adds genuine insight

The third goal is deliberately adversarial: does a model-driven pipeline produce a genuinely new reading,
or does it reproduce the theological positions already in its training data?

The pipeline is built to make that failure visible rather than hide it:

- blind clustering, with editorial labels withheld
- independent verification on a different model family
- provenance tags on every definition (`induced`, `editorial_comparison`, `consultation`)
- an audit that rejects claims resting on an editorial label as evidence, and absence claims without
  witness coverage

Whether the answer is "new insight" or "regurgitation" is a result, not an assumption.

## Engineering question

What changes when the same pipeline is orchestrated by LangGraph, a plain asyncio script,
CrewAI, OpenHands and Temporal — with AG2 providing a shared consultation service?

## Stack

- Python 3.14 (3.13 only for CrewAI), managed by `uv`
- Pydantic contracts; SQLite corpus with WAL
- STEPBible TAHOT/TAGNT, Macula clause trees, World English Bible
- Clause-unit context windows and deterministic packing
- Five orchestration drivers sharing one spine, all implemented and parity-tested
- Blackboard as the source of truth, with an async AG2 consultation service
- Metered model calls, optional local caps and a live capability probe

## Setup

```powershell
uv sync --extra dev
uv run ss --help

# Optional framework extras
uv sync --extra dev --extra langgraph --extra temporal --extra openhands
docker pull ghcr.io/openhands/agent-server:1.66.0-python

# CrewAI is Python 3.13 only; keep it in a separate environment
UV_PROJECT_ENVIRONMENT=.venv313 uv sync --python 3.13 --extra dev --extra crewai
```

Model credentials are read from the environment or a local `.env`:

```text
DEEPSEEK_API_KEY=...
GEMINI_API_KEY=...
DASHSCOPE_API_KEY=...   # Alibaba Cloud Model Studio, Singapore region
# QWEN_API_KEY=...      # accepted as an alternative name
```

Qwen is called directly through Alibaba Cloud Model Studio's OpenAI-compatible endpoint, not
OpenRouter. Use the Singapore international endpoint:

```text
https://dashscope-intl.aliyuncs.com/compatible-mode/v1
```

Use a Model Studio API key, not an Alibaba Cloud RAM AccessKey; the key must belong to the Singapore
region. Alibaba also offers a workspace-specific Singapore domain. If your Model Studio console shows
one, set it without editing YAML:

```text
DASHSCOPE_BASE_URL=https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1
```

The generic `dashscope-intl` endpoint is the default. The profile sets `enable_thinking: false`
because `qwen3.8-max` enables thinking by default, which roughly triples latency.

As of 2026-12-06 `gemini-flash` returns HTTP 402 (prepayment credits depleted). DeepSeek and
`qwen-max` work; `ss probe` records the refusal without failing the other profiles.

`ANTHROPIC_AUTH_TOKEN` is accepted as a fallback for `DEEPSEEK_API_KEY` because that is how the current
shell is configured. Check resolution with:

```powershell
uv run ss profiles
```

## Build the corpus

```powershell
uv run ss fetch          # STEPBible, CNTR, DSS and versification sources
uv run ss build-db       # parse into data/study.sqlite and enforce the count gate
uv run ss macula         # parse Macula clause XML into clause/sentence/token tables
uv run ss web            # parse the WEB USFM into verse_text
uv run ss contexts       # align occurrences and build clause-unit passages
uv run ss editions       # reconstruct per-edition readings from TAGNT
uv run ss versification  # load the English-to-Hebrew verse map
uv run ss witnesses      # ingest CNTR and DSS, coverage and witness alignment
uv run ss coverage       # report coverage and alignment outcomes
uv run ss ui             # corpus + every prepared run under runs/
uv run ss ui --corpus-only
uv run ss ui --run runs/compare/scripted/run-01
uv run ss prepare-run --out runs/test-offline --approve
uv run ss run --driver fake --run runs/test-offline
uv run ss run --driver scripted --llm fake --run runs/test-offline --force
uv run ss run --driver langgraph --llm fake --run runs/test-offline --force
UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 --extra crewai `
  ss run --driver crewai --llm fake --run runs/test-offline --force
uv run ss assemble --run runs/test-offline

# Raw findings vs the validated conclusion
uv run ss findings --run runs/compare/scripted/run-01
uv run ss findings --root runs/compare --out reports/findings-live.md

# Watch a run live (two terminals)
uv run ss run --driver scripted --llm live --run runs/test-offline --trace --force
uv run ss watch --run runs/test-offline

# One command: prepare, run, panel, thesis, audit and open the review UI
uv run ss study --out runs/study-01 --panel-runner fake
.\scripts\study.ps1 -Out runs/study-01 -PanelRunner fake
.\scripts\study.ps1 -Out runs/study-01 -Consult

# Final panel, auditable thesis and structural audit
uv run ss panel --run runs/test-offline --runner fake
uv run ss thesis --run runs/test-offline --llm fake
uv run ss audit --run runs/test-offline

# OpenHands needs Docker; Temporal needs the server on localhost:7233
uv run ss run --driver openhands --run runs/test-offline --force
uv run ss run --driver temporal --run runs/test-offline --force

# One live call per profile, then the full capability matrix
uv run ss probe --all
uv run ss probe --profile deepseek-flash --full

# Optional consultation service
uv run ss ask --run runs/test-offline --question "..." --complexity high --why "..."
uv run ss consult serve --run runs/test-offline --runner fake
uv run --python 3.13 --extra ag2 ss consult serve --run runs/test-offline --runner ag2
```

The `ag2` extra is optional and requires Python 3.13. The baseline five drivers never depend on
it; the offline `--runner fake` path works under the default Python.

The build is described step by step, including the problems encountered, in
[Dataset build](DATASET_BUILD.md).

## Documentation

| Document | What it covers |
|---|---|
| [Roadmap](ROADMAP.md) | Phase status and the remaining work |
| [Pipeline](PIPELINE.md) | The stages, the orchestration seam, and what runs concurrently |
| [Drivers](DRIVERS.md) | How each of the five drivers completes stages 2–4 |
| [Comparison](COMPARISON.md) | The cross-driver metrics, the offline matrix and the live-run blockers |
| [Budget and probe](BUDGET.md) | Token accounting, optional caps, provider refusals and the capability matrix |
| [Consultation panel](CONSULTATION.md) | Who answers blackboard questions, and how the async panel works |
| [Offline run](OFFLINE_RUN.md) | Prepared runs, the blackboard, MCP tools and the fake driver |
| [Review tool](REVIEW_TOOL.md) | The corpus and run review page |
| [Observability](OBSERVABILITY.md) | Live event tracing and the `ss watch` stream |
| [One-command study](STUDY.md) | Prepare, run, panel, thesis, audit and UI in one command |
| [Dataset build](DATASET_BUILD.md) | Every build stage and the challenges faced |
| [Terminology](TERMINOLOGY.md) | Phase-specific terms, disambiguated |

## Data sources

Raw downloads live under `data/raw/` and are gitignored.

| Source | Location | Licence |
|---|---|---|
| STEPBible TAHOT/TAGNT | `data/raw/stepbible/` | CC BY 4.0 |
| Macula Greek (SBLGNT lowfat) | `data/raw/macula/greek/` | CC BY 4.0 |
| Macula Hebrew (WLC lowfat) | `data/raw/macula/hebrew/` | CC BY 4.0 |
| World English Bible USFM | `data/raw/web/usfm/` | Public domain |
| CNTR class 1 transcriptions | `data/raw/cntr/` | CC BY-SA 4.0 |
| ETCBC DSS Text-Fabric | `data/raw/dss/` | CC BY-NC 4.0 |
| Copenhagen Alliance versification | `data/raw/versification/` | CC BY 4.0 |

Upstream sources:

- STEPBible: <https://github.com/STEPBible/STEPBible-Data>
- Macula Greek: <https://github.com/Clear-Bible/macula-greek> (`SBLGNT/lowfat`)
- Macula Hebrew: <https://github.com/Clear-Bible/macula-hebrew> (`WLC/lowfat`)
- WEB: <https://ebible.org/Scriptures/eng-web_usfm.zip>
- CNTR: <https://github.com/Center-for-New-Testament-Restoration/transcriptions>
- DSS: <https://github.com/ETCBC/dss>
- Versification: <https://github.com/Copenhagen-Alliance/versification-specification>

Attribution and licence text is recorded in [`NOTICE`](../NOTICE).

The current Macula Hebrew download contains the 227 chapters that hold occurrences, not all 929.
`ss macula` ingests whatever XML is present.

## Query the database directly

The corpus is a single SQLite file:

```text
D:\apps\spirit-study\data\study.sqlite   (317 MB, gitignored)
```

Using the SQLite CLI:

```powershell
sqlite3 data/study.sqlite
```

```sql
.tables

SELECT book, COUNT(*) AS n
FROM token
WHERE (corpus = 'hebrew_ot' AND strong_base IN ('H7307','H7308'))
   OR (corpus = 'greek_nt' AND strong_base = 'G4151')
GROUP BY book
ORDER BY n DESC;

SELECT p.start_ref, p.end_ref, p.token_count, p.text
FROM token t
JOIN occurrence_passage op ON t.occ_key = op.occ_key
JOIN passage p ON p.id = op.passage_id
WHERE t.ref = 'Gen.1.2' AND t.strong_base = 'H7307';
```

Using Python:

```python
import sqlite3

conn = sqlite3.connect("data/study.sqlite")
for row in conn.execute(
    "SELECT corpus, COUNT(*) FROM token WHERE strong_base IN ('H7307','H7308','G4151') GROUP BY corpus"
):
    print(row)
```

Key tables:

| Table | Rows | Contents |
|---|---:|---|
| `token` | 447,379 | STEPBible tokens for all 66 books |
| `edition_membership` | 1,097,636 | Tagged-edition membership per Greek token |
| `edition_reading` | 3,080 | Reconstructed focus readings per edition |
| `macula_token` | 250,427 | Macula words with clause and sentence IDs |
| `macula_clause` | 69,231 | Clause tree |
| `macula_sentence` | 13,849 | Sentence containers |
| `token_clause` | 774 | Occurrence → clause mapping with confidence |
| `passage` | 760 | Built clause-unit windows |
| `occurrence_passage` | 774 | Occurrence → passage link |
| `verse_text` | 31,098 | WEB verses |
| `witness` | 370 | CNTR and DSS witnesses |
| `witness_verse` | 51,163 | Per-witness verse status |
| `witness_token` | 36,992 | Witness words stored for focus verses |
| `witness_alignment` | 143,410 | Focus occurrence → witness reading |
| `witness_coverage` | 2,693 | Per-witness book/chapter coverage |
| `variant_verse` | 20 | Flagged variant-sensitive verses |
| `versification` | 2,031 | English → org verse mappings |

The database runs in WAL mode. While a process is writing you may see `study.sqlite-wal` and
`study.sqlite-shm`; they are temporary and checkpoint into the main file.

## Data licences

Derived data combines CC BY 4.0, CC BY-SA 4.0 and CC BY-NC 4.0 sources. The combined dataset is
**CC BY-NC-SA** and is not for commercial use. Raw source files are not redistributed. Attribution is
recorded in [`NOTICE`](../NOTICE). The World English Bible is public domain.
