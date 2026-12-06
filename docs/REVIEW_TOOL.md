# Review Tool

The review page is a **static, self-contained HTML file** generated from the corpus database. It exists
so a human can inspect the input data before trusting any model output: the original-language context
window, the WEB rendering for orientation, and the provenance of every occurrence.

It is not a live application. There is no server, no database connection at view time, and no
dependencies. The data is embedded as JSON when the page is generated.

## Quick start

```powershell
uv run ss ui
```

This writes `reports/context-review.html` and opens it in the default browser. To choose another path:

```powershell
uv run ss ui --output reports/my-review.html
```

The current page is ~4.4 MB and contains 774 occurrences and 760 passages.

## How it is built

```
SQLite (data/study.sqlite)
        │
        ▼
report/review.py · build_payload()
        │  occurrences, passages, WEB verses, notes
        ▼
JSON embedded in an HTML template
        │
        ▼
reports/context-review.html
```

The generator is `src/spirit_study/report/review.py`. It does three things:

1. **Query** — one join across `token`, `occurrence_passage`, `passage`, and `token_clause`, filtered to
   the focus lexemes (H7307, H7308, G4151).
2. **Assemble** — for each distinct passage, load its Macula tokens by rowid range and its WEB verses by
   reference range.
3. **Render** — serialise the payload into the `<script id="data">` block of a fixed HTML/CSS/JS
   template.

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

## Using the page

### Sidebar

- **Search** matches against reference, surface form, gloss, Strong's base, method, book, the full
  original-language window, and the WEB text. The index is precomputed once at load, so typing is cheap.
- **Corpus** filters Hebrew or Greek.
- **Book**, **method**, and **sense** filter independently and combine.
- The count shows `filtered of total`.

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

The page is a snapshot, not a view. Re-run it after any change to the corpus, Macula tables, passages, or
WEB text:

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

- **Static snapshot.** Data changes are not reflected until the page is regenerated.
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

The natural next additions are a witness selector and a per-witness reading column beside the base
text.

## File map

| Path | Role |
|---|---|
| `src/spirit_study/report/review.py` | Payload builder and HTML template |
| `src/spirit_study/cli.py` (`ui`) | CLI entry point; writes and opens the page |
| `reports/context-review.html` | Generated artifact (gitignored) |
