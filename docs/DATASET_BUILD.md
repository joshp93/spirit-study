# Dataset Build

This document records how the corpus was built, in the order the pipeline runs, and the problems that
had to be solved at each stage. It is both a reproduction guide and a record of the data's limitations.

## Rebuild order

```powershell
uv run ss fetch        # 1. STEPBible, CNTR, DSS and versification sources
uv run ss build-db     # 2. Parse STEPBible into SQLite; enforce the count gate
uv run ss macula       # 3. Parse Macula XML into clause/sentence/token tables
uv run ss web          # 4. Parse the World English Bible
uv run ss contexts     # 5. Token alignment, clause units, passages, packing
uv run ss editions     # 6. Reconstruct per-edition readings from TAGNT
uv run ss versification  # 7. Load the English-to-Hebrew verse map
uv run ss witnesses    # 8. Ingest CNTR and DSS, coverage, witness alignment
uv run ss coverage     # 9. Report coverage and alignment outcomes
uv run ss ui           # 10. Generate the review page
```

Raw inputs live under `data/raw/`. The derived database is `data/study.sqlite` (317 MB).

---

## Stage 0 — Scope

The study is limited to the lexemes behind the English word "spirit":

| Language | Lexeme | Strong's |
|---|---|---|
| Hebrew | רוּחַ (*ruach*) | H7307 |
| Aramaic | רוּחַ | H7308 |
| Greek | πνεῦμα (*pneuma*) | G4151 |

**Selection is by Strong's base number, never by the sense letter.** The editorial letters record one
opinion about which sense is which:

- `G` = spirit
- `H` = breath / wind
- `I` = side
- `J` = temper

They are stored as `editor_sense_hint` and displayed, but they are not used to filter the population.
Filtering on `H7307G` would make the study incapable of discovering anything the editors did not already
distinguish.

---

## Stage 1 — STEPBible download

`uv run ss fetch` downloads six tab-delimited files (~96 MB total):

- `TAHOT Gen-Deu`, `Jos-Est`, `Job-Sng`, `Isa-Mal` — tagged Hebrew Old Testament
- `TAGNT Mat-Jhn`, `Act-Rev` — tagged Greek New Testament

Source: <https://github.com/STEPBible/STEPBible-Data>, CC BY 4.0.

Each file is hashed (SHA-256) and recorded in `data/raw/stepbible/manifest.json`.

---

## Stage 2 — STEPBible parse

The files are not a simple TSV. Two details drive the parser:

### Record identification

Each word is a line whose first field looks like:

```text
Gen.1.1#01=L
Dan.4.8(4.5)#12=L
Mat.1.1#01=NKO
```

The parenthetical is a **second versification** (Hebrew vs English numbering). The suffix is the text
type. Interlinear lines start with `#` and are skipped; they would otherwise double-count every word.

### The dStrongs column

The Strong's information lives in one field per word. It is a slash-separated sequence of elements:

```text
H9003/{H7225G}
{ H7307G } / H9020
H9005/{H7307H}
```

- The **braced** element is the lexical root.
- Prefixes and suffixes sit outside the braces.
- `H9xxx` codes are grammatical morphemes (article, conjunction, pronominal suffix), not lexemes.
- The **Alternative Strongs** column is never used; it is a verified source of false positives.

### Token counts

| Measure | Count |
|---|---:|
| OT tokens (H7307 + H7308) | 389 |
| NT tokens (G4151) | 385 |
| NT tokens present in SBLGNT | 377 |
| G4151 readings recorded only in the variants column | 2 |

The 389 OT tokens split as H7307 = 378 and H7308 = 11. All are type `L` (Leningrad).

### Challenge: 386 is not a real number

The planning estimate for Greek was 386. It could not be reproduced. TAGNT is an **amalgam** across
editions: it includes readings that are only in TR or Byz and are not in SBLGNT at all. The real
breakdown is:

- 385 tokens with G4151 as their main tag
- 377 of those present in SBLGNT (the base text)
- 2 further verses (Acts 18:5, Eph 5:9) where G4151 appears only in TAGNT's meaning-variants column

The gate therefore checks four numbers, not one. Any change that moves them fails loudly.

### Challenge: dual versification

58 TAHOT word slots are duplicated because the same text appears under two numbering systems, e.g.
`Num.26.1` and `Num.26.1(25.19)`. The occurrence key includes the alternative reference and the text
type:

```text
hebrew_ot:Num.26.1#01:L
hebrew_ot:Num.26.1(25.19)#01:L
```

Without that, the insert fails on a uniqueness constraint.

### Challenge: ketiv / qere

Ketiv (written) and qere (read) can share a word slot. Including the text type in the key keeps them
distinct. For the focus lexeme all 389 Hebrew occurrences are `L`.

### Challenge: Nahum's book code

STEPBible codes Nahum as **`Nam`**, not `Nah`. Every Nahum token was initially tagged
`corpus_section = Unknown`. The section table now includes `Nam`; a rebuild confirms 558 Nahum tokens
are correctly classified as Latter Prophets.

---

## Stage 3 — Count gate

`uv run ss counts` enforces the gate and prints the breakdown. It is the first point at which the build
is either right or wrong. Nothing downstream is trusted until it passes.

---

## Stage 4 — Macula acquisition

Macula adds the clause and sentence structure that STEPBible lacks.

- **Macula Greek** (`SBLGNT/lowfat`): 27 book files, downloaded in full (28 XML files including an index).
- **Macula Hebrew** (`WLC/lowfat`): only the **227 chapters** containing focus occurrences were
  downloaded, out of 929.

Source: <https://github.com/Clear-Bible/macula-greek> and
<https://github.com/Clear-Bible/macula-hebrew>, CC BY 4.0.

### Challenge: the flattened TSV is not enough

Macula publishes a convenient single TSV per corpus, but it is **flat**: it has word-level features and
no clause or sentence IDs. The tree exists only in the XML. The parser therefore reads the lowfat XML,
where clauses are `<wg class="cl">` and sentences are `<sentence>`.

### Challenge: Git LFS

The Hebrew TSV is stored in Git LFS (84 MB actual content). A raw GitHub URL returns a 133-byte pointer
file, not data. The lowfat XML path avoids LFS entirely and is what the build uses.

---

## Stage 5 — Macula parse

Files are parsed one at a time. The walker carries the innermost clause and sentence down the tree:

```python
if element.tag == "sentence":          sentence_id = next_sentence()
elif element.tag == "wg" and element.get("class") == "cl":
                                        clause_id = next_clause()
elif element.tag == "w":                record_token(clause_id, sentence_id)
```

Output:

| Measure | Count |
|---|---:|
| Macula tokens | 250,427 |
| Clauses | 69,231 |
| Sentences | 13,849 |

Clause and sentence IDs are global within a corpus, e.g. `hebrew_ot:c4`, `greek_nt:s1142`.

### Challenge: Hebrew sentences are verse-shaped

In Macula Hebrew, `<sentence>` wraps a single verse. Using sentence-level expansion would therefore
collapse back to verse-by-verse windows — exactly what the research is trying to avoid. Greek sentences
are genuine discourse units; Hebrew ones are not.

The solution is the **clause unit**, described in the next stage.

---

## Stage 6 — Token alignment (STEPBible ↔ Macula)

This is the step that lets a STEPBible occurrence inherit a Macula clause. It is **token alignment**,
not witness alignment.

The two token streams are not parallel:

- STEPBible combines prefixes with their word: `וְ/רוּחַ` is one token.
- Macula splits morphemes: `וְ`, `רוּחַ`, `אֱלֹהִים`.
- TAGNT is an amalgam; Macula Greek follows SBLGNT only, so TR/Byz-only words have no counterpart.

Within each verse, the surfaces are normalised and aligned with a dynamic program that allows one
STEPBible token to match a concatenation of up to three Macula tokens. Gaps on either side are allowed;
the traceback produces the mapping.

Confidence is the share of STEPBible tokens in the verse that found a Macula counterpart. The mapping is
stored in `token_clause` with one of four methods:

| Method | Meaning | Share of 774 |
|---|---|---:|
| `macula` | Direct match | 750 |
| `nearest` | Closest aligned token in the verse; confidence halved | 22 |
| `sentence_only` | Verse's Macula sentence; confidence zero | 0 |
| `unmapped` | No Macula data; fall back to ±3 verses | 2 |

The counts changed in P3. TAHOT's primary reference is English numbering; Macula Hebrew uses
Hebrew (org) numbering. Aligning on the English verse number mismatched Psalms, Joel and
similar books by one verse. Every token now carries `ref_org`, and both Macula alignment and
witness alignment group by it. That fixed the Psalm windows and reduced `nearest` from 36 to
22.

---

## Stage 7 — Clause units and passages

A **clause unit** is a maximal run of consecutive Macula tokens sharing the same innermost clause. Units
partition the text at clause boundaries without overlapping, which is what makes sub-verse Hebrew
expansion possible.

For an occurrence, the window builder:

1. finds the unit containing the focus token;
2. expands outward, alternating sides to stay balanced;
3. stops at the 120-token floor, or refuses an addition that would exceed 600 tokens;
4. will not cross a book boundary;
5. will not jump more than one chapter, because only chapters containing occurrences were downloaded.

The result is stored in `passage`, and `occurrence_passage` links each occurrence to it.

| Measure | Count |
|---|---:|
| Passages | 760 |
| Occurrences with a passage | 774 / 774 |
| Fallback passages | 2 |

Example: Gen 1:2 רוּחַ now yields `GEN 1:1!1 → GEN 1:7!17` (120 tokens), balanced around the focus.
Ezekiel 37:9 yields `EZK 37:6!10 → 37:11!4`.

---

## Stage 8 — Packing

Passages are sorted deterministically and packed greedily under a token budget. A passage larger than
the budget is still placed in its own pack; it is never split.

Current result: **5 packs, 92,988 tokens, largest 19,942** against a 20,000-token budget.

A **pack** is an analyst work unit. It is not a passage and not a window.

---

## Stage 9 — World English Bible

Source: <https://ebible.org/Scriptures/eng-web_usfm.zip>, public domain.

The archive contains 87 files, including front matter, glossary and apocryphal books. The parser:

- reads `\id`, `\c`, `\v` markers;
- strips footnotes (`\f … \f*`), cross-references (`\x … \x*`), and word markers
  (`\w word|strong="…"\w*`);
- keeps text-bearing poetry/paragraph markers;
- restricts ingestion to the 66 canonical books.

Result: **31,098 verses**.

### Challenge: versification

WEB uses English numbering; the Hebrew tokens use MT numbering. Psalm titles and a few prophetic books
can differ by a verse. The join is currently best-effort, with verse 0 treated as verse 1. A proper
versification map is a P3 item.

---

## Stage 10 — Review page

`uv run ss ui` builds `reports/context-review.html`. It embeds occurrences, passages and WEB verses as
JSON in a static template. See [REVIEW_TOOL.md](REVIEW_TOOL.md) for the payload schema and UI details.

---

## Stage 11 — Edition reconstruction

TAGNT records, for each Greek word, which editions contain it and whether it is displaced in
that edition's word order. `edition_membership` stores the raw membership; `edition_reading`
turns it into a reconstructed position for every focus occurrence.

Only the eight Greek editions are reconstructed: **NA27, NA28, TR, Tyn, Treg, SBL, Byz, WH**.
The TAGNT edition column also contains translation labels (KJV, NIV) and manuscript sigla
(01, 03, P66, Coptic, Latin, Syriac). Those are not Greek editions and are filtered out.

Displacement is encoded as `»n` (move later by *n*) or `«n` (move earlier by *n*). For each
edition, present words are sorted by `word + delta`, and their rank becomes the reconstructed
position.

| Measure | Value |
|---|---:|
| Edition memberships | 1,097,636 |
| Focus-edition rows | 3,080 |
| Focus verses reconstructed | 350 |

The focus-edition rows include editions where the lexeme is absent (present = 0), so the
absence itself is queryable rather than inferred.

## Stage 12 — Versification

WEB uses English numbering; the Hebrew base uses MT (org) numbering. TAHOT's primary `ref` is
English and its parenthetical `ref_alt` is org, so every token stores a canonical `ref_org`.
The Copenhagen Alliance `eng.json` map is loaded into `versification` as English → org verse
rows. The reverse lookup is used when the review page renders a Hebrew passage: each org verse
is mapped to its English verse before the WEB text is fetched.

Psalm titles are the clearest case: org Psalm 3:1 (the title) maps to English Psalm 3:0, which
has no WEB verse, and org Psalm 3:2 maps to WEB Psalm 3:1.

| Measure | Value |
|---|---:|
| English → org mappings | 2,031 |

## Stage 13 — CNTR witnesses

The CNTR `class 1` set contains 130 transcriptions of the earliest Greek witnesses, including
Sinaiticus (01), Alexandrinus (02), Vaticanus (03), Ephraemi (04) and Bezae (05). They use the
Manuscript Encoding Specification (MES).

Parsing rules:

- a verse line starts with a 9-digit book/chapter/verse code;
- `/`, `\` and `|` are line/page/column breaks and are stripped;
- `&`, `*`, `%` and `^` mark lacunae and damaged characters, and set the verse status to
  `lacunose`;
- `~` and `+` mark supplied words, which are kept but flagged;
- `=` marks nomina sacra (`=πνσ`, `=θσ`, `=ιυ`), which are expanded to full forms for matching;
- a run of `x{...}` and `{...}` blocks is a correction; only the final edit is used.

| Measure | Value |
|---|---:|
| Files | 130 |
| Verse lines | 41,956 |
| Words | 714,590 |
| Words stored in focus verses | 34,415 |

## Stage 14 — Dead Sea Scrolls

The ETCBC CACCHT dataset is a Text-Fabric corpus. Only the biblical scrolls with a book,
chapter and verse reference are used. A word does not carry a scroll feature directly; the
`oslots` edge is walked from word → sign → line → scroll, using the `scroll` feature on lines.

DSS book codes differ from the corpus codes (`Ex`, `Ps`, `1Sam`, `1Kgs`, `Ezek`, `Joel`,
`Amos`, `Nah`, `Zech`, `Eccl`, `1Chr`, …) and are mapped to the STEPBible spellings. A word's
surface may contain reconstruction flags (`ר[ וח`, `ר#ו?ח`); non-Hebrew characters are
stripped before the consonantal skeleton is computed. The lexeme feature is used to mark the
focus word, so a defective spelling such as `רחות` is still recognised as the same lexeme.

Every DSS verse is marked `lacunose`. A DSS scroll can therefore support an *agreement*, but
it can never support an *absence* claim.

| Measure | Value |
|---|---:|
| Scrolls | 240 |
| Verses | 9,211 |
| Words | 164,442 |
| Words stored in focus verses | 2,462 |

## Stage 15 — Coverage and witness alignment

`witness_coverage` aggregates verse status per witness, book and chapter. A missing verse is
classified as:

- `lacuna` if the witness covers that chapter or book;
- `not_covered` if it does not.

Neither is an absence. Only a `present` verse can produce an absence reading.

Witness alignment is a deterministic dynamic program over normalised tokens. A base token may
match exactly one witness token, or a concatenation of up to three witness tokens (Hebrew
prefixes are often separate words in a manuscript). Fuzzy concatenation is not allowed: the
joined witness string must equal the base token.

Because global alignment can drift, the focus token is re-matched in a ±3-token window around
its expected position. Two tokens count as the same lexeme when both carry the focus stem
(πνευμ/πν in Greek, רוח in Hebrew), which makes inflected forms (`πνεύματος`, `πνεύματι`)
agree while still excluding unrelated words.

Confidence is the share of tokens accounted for on both sides. Below 0.5 the whole alignment is
marked `excluded`; absence additionally requires at least 0.7 confidence and a `present` verse.

| Outcome | Rows |
|---|---:|
| Aligned | 2,034 |
| Agrees | 2,034 |
| Variant | 0 |
| Absent (gap in a present verse) | 24 |
| Excluded (low confidence) | 43 |
| Lacuna | 6,975 |
| Not covered | 134,334 |
| Coverage rows | 2,693 |

The zero variant count is a deliberate consequence of the confidence rule: positions where the
witness does not carry the focus lexeme and the alignment is not strong enough to place a
different word are recorded as `excluded`, not as variants. They remain queryable and are
never silently treated as agreements.

Variant-sensitive verses are flagged separately in `variant_verse` (Mark 16:9–20, John
7:53–8:11, 1 John 5:7–8, and 16 others).

---

## Challenges at a glance

| Challenge | Consequence | Resolution |
|---|---|---|
| Dual versification | Duplicate word slots | Include alt reference and text type in the occurrence key |
| Ketiv / qere | Same slot, different reading | Text type in the key |
| STEPBible combines prefixes | Token streams do not align 1:1 | Concatenation-aware token alignment |
| TAGNT is an amalgam | TR/Byz-only words have no Macula token | Alignment gaps; edition membership recorded |
| 386 was not reproducible | Gate could not be trusted | Four explicit counts: 389 / 385 / 377 / 2 |
| Nahum coded `Nam` | Section tagged `Unknown` | Corrected section table |
| Macula TSV is flat | No clause IDs | Parse lowfat XML |
| Hebrew TSV is in LFS | Raw URL returns a pointer | Use the XML path |
| Hebrew sentences are verses | Verse-shaped windows | Clause units |
| Only 227 chapters downloaded | Expansion could jump a chapter | ±1 chapter guard |
| WEB versification differs | Possible off-by-one join | Copenhagen Alliance org/eng map |
| USFM markup | Footnote text would contaminate verses | Marker stripping |
| TAGNT edition column mixes editions, translations and sigla | Spurious editions in reconstruction | Keep only NA27, NA28, TR, Tyn, Treg, SBL, Byz, WH |
| Edition displacement `»`/`«` | Membership alone does not give word order | Signed sort key per edition |
| CNTR corrections are runs of braced edits | Original and corrected readings would both be kept | Use only the final edit |
| CNTR nomina sacra | `=πνσ` would not match πνεῦμα | Expand common abbreviations for matching |
| DSS words have no direct scroll feature | DSS words would have no witness identity | Walk `oslots`: word → sign → line → scroll |
| DSS book codes differ | Focus verses would not join the base | Explicit book-code map |
| DSS reconstruction flags | `ר[ וח` would not match רוח | Strip non-Hebrew characters before normalising |
| Fragmentary witnesses | A gap could be misread as an omission | Every DSS verse is `lacunose`; no absence claims |
| Global alignment drifts | Focus word mapped to a neighbouring word | Exact concatenation + ±3-token local re-match |
| Inflected forms differ | `πνεύματος` would look like a variant of `πνεῦμα` | Lexeme-stem similarity |
| 1 John 5:7 and `:K` readings | Low-confidence rows could pollute claims | Excluded and counted, never silently kept |

## Current totals

| Measure | Value |
|---|---:|
| STEPBible tokens | 447,379 |
| Macula tokens | 250,427 |
| Macula clauses | 69,231 |
| Macula sentences | 13,849 |
| Focus occurrences | 774 |
| Passages | 760 |
| Packs | 5 (92,988 tokens) |
| WEB verses | 31,098 |
| Edition memberships | 1,097,636 |
| Witnesses | 370 (130 CNTR + 240 DSS) |
| Witness verses | 51,163 |
| Coverage rows | 2,693 |
| Witness alignments | 143,410 |
| Variant-sensitive verses | 20 |
| Database size | see `data/study.sqlite` |
