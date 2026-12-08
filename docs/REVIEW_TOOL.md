# Review Tool

The review page is a **static, self-contained HTML file** generated from the corpus database and any
prepared runs. It exists so a human can inspect both the input data and the model output: the
original-language context window, the WEB rendering for orientation, the occurrence provenance, the raw
analyst findings, the synthesis decisions, the verification rounds and the consultation transcripts.

It is not a live application. There is no server, no database connection at view time, and no
dependencies. The data is embedded as JSON when the page is generated.

## Quick start

```powershell
uv run ss ui
```

This writes `reports/context-review.html` (relative to the project root) and opens it in the default
browser. By default it includes the corpus **and every prepared run with a blackboard under the
project's `runs/` directory**, so the run selector is populated even when the command is run from
another working directory.

```powershell
# Corpus only, the original page
uv run ss ui --corpus-only

# One specific run
uv run ss ui --run runs/compare/scripted/run-01

# Every run below a comparison root
uv run ss ui --runs-root runs/compare

# Choose another path
uv run ss ui --output reports/my-review.html
```

With the full local `runs/` tree the page is about 6.9 MB and contains 774 occurrences, 760 passages
and 22 runs.

## How it is built

```
SQLite (data/study.sqlite)          runs/<id>/run.json, packs.json,
        │                           blackboard.sqlite, result.json
        ▼                                   │
report/review.py · build_payload()          │
        │  occurrences, passages, WEB verses│
        │                                   ▼
        │                    report/run_review.py · build_run_payloads()
        │                       findings, questions, consultations,
        │                       definition decisions, verification rounds
        ▼                                   │
JSON embedded in an HTML template ◄─────────┘
        │
        ▼
reports/context-review.html
```

The generator is `src/spirit_study/report/review.py` for the corpus and
`src/spirit_study/report/run_review.py` for the run views. `review_page.py` holds the HTML, CSS and
JavaScript template.

For the corpus it does three things:

1. **Query** — one join across `token`, `occurrence_passage`, `passage`, and `token_clause`, filtered to
   the focus lexemes (H7307, H7308, G4151).
2. **Assemble** — for each distinct passage, load its Macula tokens by rowid range and its WEB verses by
   reference range.
3. **Render** — serialise the payload into the `<script id="data">` block of a fixed HTML/CSS/JS
   template.

For each run it reads the frozen manifest and packs, every blackboard entry, and `result.json` when the
run has been assembled. Identical frozen packs are loaded once and shared across runs by `packs_hash`.

## What the page carries

### Occurrences

| Key | Meaning |
|---|---|
| `k` | `occ_key` — stable occurrence identifier |
| `r` | STEPBible reference, e.g. `Gen.1.2` |
| `c` | Corpus (`hebrew_ot` / `greek_nt`) |
| `b`, `ch`, `v` | Book, chapter, verse |
| `s` | Surface form |
| `tr` | Transliteration |
| `g` | Gloss |
| `m` | Morphology |
| `st` | Strong's base |
| `se` | Editorial sense letter (G/H/I/J), or null |
| `cl` | Macula clause ID |
| `cf` | Token-alignment confidence |
| `me` | Token-alignment method |
| `p` | Passage ID |
| `fr` | Macula rowid of the focus token (null for fallback) |

### Passages

| Key | Meaning |
|---|---|
| `s`, `e` | Start and end Macula references |
| `n` | Token count |
| `src` | Window source (`macula` or `fallback`) |
| `t` | Tokens as `[rowid, ref, surface]` |
| `w` | WEB verses as `[chapter, verse, text]` |

### Notes

`sense_notes`, `method_notes`, and `context_notes` drive the collapsible key, so the explanations are
data rather than hard-coded prose in the HTML.

### Runs

Each run payload carries:

| Key | Meaning |
|---|---|
| `run_id`, `path`, `driver` | Run identity; `driver` is null until assembled |
| `created_at`, `occurrences`, `spec_hash`, `packs_hash` | Frozen run metadata |
| `packs` | Pack ID, token count, passage/occurrence counts, prompt characters |
| `usage`, `wall_seconds` | Calls, tokens, estimated cost and elapsed time from `result.json` |
| `findings` | Raw blackboard findings with analyst, claim, confidence, method, evidence, caveats and packs |
| `questions` | Analyst questions with complexity, confidence, disagreement, evidence, status and answer link |
| `consultations` | Panel answers with participants, model profiles, full transcript, conclusion, confidence and dissent |
| `definitions` | Raw `decision` entries that contain a definition, including revisions |
| `verifications` | Verification rounds assembled into `result.json` |
| `final_definition` | The validated definition, annotated with its pack coverage |
| `panel` | The final-panel review (`panel.json`), with transcript, verdict, concerns and dissent |
| `thesis` | The auditable thesis record (`thesis.json`) when one has been written |
| `unresolved` | Unresolved disputes recorded in the result |

Pack attribution is derived, not stored on the finding. A finding belongs to the pack that contains any
occurrence it cites; a question's pack is read from its entry ID (`question:<pack>:<id>`). Synthesis and
verification are global, so their records carry the set of packs whose findings they cite.

## Run views

The header has four tabs:

- **Corpus** — the original context review.
- **Analyst findings** — every raw finding, with a pack filter, analyst filter, confidence filter,
  free-text search, and a cited/uncited filter against the final definition.
- **Synthesis** — the assembled final definition, every raw definition decision, and every verification
  round with per-check verdicts.
- **Consultation panel** — every analyst question, its panel answer, the full discussion transcript,
  dissent and any consultation error.

When runs are included the page opens on **Analyst findings**. The run selector lists driver, run ID and
path, newest first. The pack selector applies to all three run tabs.

### Analyst findings

Each row shows the finding ID, analyst, confidence and pack. Selecting one shows the full claim, method,
caveats, stats and every evidence reference. Occurrence references are buttons: clicking one switches to
the **Corpus** tab and selects that occurrence, so a model claim can be checked against the original
window and WEB orientation text.

The panel also marks whether the assembled final definition cites the finding, and lists every definition
decision that does.

### Synthesis

The final definition is shown first, with its statement, scope, confidence, sources, supporting findings,
occurrences and consultations, and the packs its evidence covers. Below it are the raw definition
decisions from the blackboard, including revisions, and the verification rounds.

Each verification check shows the target, verdict and reason; citation checks expand per target. Clicking
a finding target opens it in the findings tab.

When `panel.json` or `thesis.json` exists, the same tab shows the final panel verdict, transcript,
concerns and dissent, and the thesis title, abstract, claim/section counts and dissent.

### Consultation panel

The question list shows the question ID, pack, status, complexity and whether an answer exists. Selecting
a question shows:

- the question text (`why_it_matters`), evidence refs, complexity, analyst confidence and disagreement;
- the panel's conclusion and confidence;
- participants and the model profile behind each one;
- dissent, recorded rather than voted away;
- the full speaker-by-speaker transcript.

If the run used `--consult off`, the question remains in the list with no answer, and the page says so.
Abandoned questions show the recorded error.

## Using the page

### Sidebar

- **Search** matches against reference, surface form, gloss, Strong's base, method, book, the full
  original-language window, and the WEB text. The index is precomputed once at load, so typing is cheap.
- **Corpus** filters Hebrew or Greek.
- **Book**, **method**, and **sense** filter independently and combine.
- The count shows `filtered of total`.

### Run filters

Above the run tabs:

- **Run** selects one prepared run. Runs are ordered newest first and labelled with driver, run ID and
  path.
- **Pack** restricts findings, questions and consultations to one analyst work unit. Synthesis records
  are restricted to definitions that cite findings from that pack, and verification checks to that pack
  plus the definition check.
- **Search** matches finding claims, IDs, evidence and caveats, or question text, evidence, answers and
  errors, depending on the active tab.

Each run tab adds its own filters: confidence, analyst and cited status for findings; status and
complexity for questions. The count always shows `filtered of total`.

### Key

The **Key · senses & methods** panel is collapsed by default. It explains:

- every sense letter: H7307G = spirit, H7307H = breath/wind, H7307I = side, H7307J = temper,
  H7308 = Aramaic spirit, G4151G = spirit, G4151H = breath/wind
- every token-alignment method: `macula`, `nearest`, `sentence_only`, `unmapped`
- the two window sources: `macula` and `fallback`
- how confidence is computed

The same explanations appear as hover tooltips on the badge, method, and window-source labels.

### Detail pane

The left card is the **original-language window**. The right card is the **WEB** rendering of the same
reference range. Above them are the metadata: Strong's base and sense hint, transliteration, morphology,
gloss, clause ID, confidence and method, token count and window source, and the exact start → end
references.

Hebrew is rendered right-to-left; Greek left-to-right. The WEB is labelled **orientation only** — it is
there to help a human place the passage, not to serve as evidence.

## How highlighting works

The focus token is highlighted by **Macula rowid** (`fr`), not by string matching. This matters because
the same surface can repeat inside one window.

```js
const isFocus = o.fr ? t[0] === o.fr : (!highlighted && t[2] === o.s);
```

- For a mapped occurrence, the passage token whose rowid equals `fr` is marked.
- For a fallback occurrence, there is no Macula token, so the first surface match is marked instead.

## Regenerating

The page is a snapshot, not a view. Re-run it after any change to the corpus, Macula tables, passages,
WEB text, or run blackboards:

```powershell
uv run ss build-db
uv run ss macula
uv run ss web
uv run ss contexts
uv run ss versification
uv run ss ui
```

`ss ui` requires `data/study.sqlite`, the `passage` / `occurrence_passage` tables, and the
`versification` map. Run `ss contexts` and `ss versification` first.

## Limitations

- **Static snapshot.** Data changes are not reflected until the page is regenerated. Re-run `ss ui`
  after a driver, `ss assemble`, `ss consult serve` or `ss ask`.
- **Structured output, not provider text.** The blackboard stores the parsed finding, question,
  consultation and definition objects. It does not store the raw HTTP reply body or the rendered prompt
  bodies, so the page cannot show the model's exact prose before parsing.
- **Baseline consultation is empty.** The comparison runs use `--consult off`, so most runs show
  questions but no transcripts. Use `runs/test-consult`, `ss consult serve` or the separate `--consult on`
  experiment to populate the panel view.
- **Versification.** The WEB join maps each org verse through the Copenhagen Alliance table before
  fetching the English text, so Psalm titles, Joel and similar books line up. The page still does not
  render a verse that maps to English verse 0.
- **Orientation text only.** The WEB is a public-domain translation shown for human placement. It is not
  used in any analysis.
- **Witness data is not displayed yet.** CNTR and DSS readings are ingested and queryable through
  `ss coverage` and the `witness_alignment` table, but this page still shows only the base spine and
  Macula syntax. A witness selector and per-witness reading column are the next UI step.
- **Not a critical apparatus.** It shows one base text plus Macula's parse, not a full collation.
- **Apocrypha excluded.** WEB ingestion is restricted to the 66 canonical books.

## Extending it

The payload is deliberately small and additive. To add a new field:

1. Add the column to the relevant query in `build_payload`.
2. Add the short key to the occurrence/passage dictionary.
3. Use it in the template.
4. Keep the key explanations in `SENSE_NOTES`, `METHOD_NOTES`, and `CONTEXT_NOTES` rather than hard-coding
   prose in the HTML.

For a run field, add it in `run_review.py`, expose it in the run JSON, and render it from the
corresponding tab function in `review_page.py`.

The natural next additions are a witness selector and a per-witness reading column beside the base
text.

## File map

| Path | Role |
|---|---|
| `src/spirit_study/report/review.py` | Corpus payload builder and page generator |
| `src/spirit_study/report/run_review.py` | Run blackboard, pack and result payload builder |
| `src/spirit_study/report/review_page.py` | HTML, CSS and JavaScript template |
| `src/spirit_study/cli.py` (`ui`) | CLI entry point; writes and opens the page |
| `reports/context-review.html` | Generated artifact (gitignored) |
