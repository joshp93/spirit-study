# Terminology

Several words mean different things at different stages of this project. This glossary fixes the
vocabulary so that "alignment", "reading", "passage" and "confidence" are not ambiguous.

The most important distinction: **token alignment** is the STEPBible ↔ Macula mapping;
**witness alignment** is the manuscript ↔ base-text mapping added in P3. They are different problems
with different failure modes.

---

## Corpus and text

| Term | Meaning | Not to be confused with |
|---|---|---|
| **Lexeme** | The abstract word being studied: Hebrew/Aramaic רוּחַ (H7307/H7308), Greek πνεῦμα (G4151). | A surface form such as רוּחַ or πνεύματος; an English gloss such as "spirit". |
| **Base spine** | The text used for indexing and selection: Leningrad (TAHOT/WLC) for Hebrew, SBLGNT for Greek. | A manuscript witness; a critical apparatus; an English translation. |
| **Token** | One word record in a tokenised text. STEPBible and Macula tokenise the same verse differently. | An occurrence (only the tokens matching the lexeme). |
| **Occurrence** | A base-spine token whose Strong's base matches the lexeme. There are 774. | Every token in the corpus; a Macula token. |
| **Focus occurrence** | The specific occurrence being windowed and highlighted. | Any occurrence in the same passage. |
| **Strong's base** | The numeric identifier without the editorial letter, e.g. H7307. This is the selection key. | The editorial sense letter, which is not a selection key. |
| **Sense hint** / **editorial subdivision** | The trailing letter on a disambiguated Strong's number: G = spirit, H = breath/wind, I = side, J = temper. Stored as `editor_sense_hint`. | A definition; a usage cluster; evidence of meaning. |
| **Editorial anchoring** | The failure mode where the pipeline merely confirms the editorial sense split because it used the labels as inputs. | Legitimate post-hoc comparison with the editorial split. |
| **Clause** | A Macula syntactic unit (`<wg class="cl">`). Clauses can nest. | A sentence; a clause unit. |
| **Sentence** | A Macula `<sentence>` container. In Greek it is a discourse unit; in Hebrew it wraps one verse. | A clause; a passage. |
| **Clause unit** | A maximal run of consecutive Macula tokens sharing the same innermost clause. Units partition the text and do not overlap. | A clause (which may nest and overlap); a sentence. |
| **Passage** / **window** | The stored context artefact: a contiguous run of clause units around a focus occurrence. "Passage" is the database row; "window" is the concept. | A pack; a verse range; the whole chapter. |
| **Pack** | A deterministic set of passages assembled for one analyst under a token budget. | A passage; a window; a driver run. |
| **Versification** | The chapter/verse numbering system. Hebrew (MT) and English numbering differ in places. | The text itself; the canon. |
| **org / eng schemes** | `org` is the Hebrew-based reference scheme; `eng` is the standard English scheme. The stored map converts WEB (English) verses to base (org) verses. | A different manuscript; a different canon. |
| **ref_org** | The canonical Hebrew/org reference on every base token. TAHOT's primary `ref` is English; `ref_alt` supplies the org number where the two differ. | The English display reference; the Macula rowid. |
| **Amalgam** | TAGNT's construction: one token stream containing readings from several editions, with per-word membership flags. | A parallel edition matrix; a manuscript. |
| **Edition** | A scholarly text, e.g. SBLGNT, NA28, Byzantine, Textus Receptus. | A manuscript witness. |
| **Edition reading** | A word's presence or displacement in a named edition, from TAGNT. | A manuscript reading. |
| **Witness** | A specific manuscript or manuscript family, e.g. Sinaiticus, Vaticanus, a CNTR transcription, a DSS scroll. | An edition; the base spine. |
| **Witness verse status** | `present` (transcribed text), `lacunose` (fragmentary or damaged), `absent` (the transcription explicitly omits the verse). | A claim that the witness lacks a word. |
| **Not covered** | The witness has no verse in that chapter or book. It says nothing about the reading. | A lacuna; an absence. |
| **Variant-sensitive verse** | A verse flagged because its text is disputed across witnesses (e.g. Mark 16:9–20, John 7:53–8:11, 1 John 5:7–8). | A variant reading detected at a focus position. |
| **Manuscript** | A physical handwritten copy. The project has access to transcriptions of some, images of others. | An autograph (which we do not possess). |
| **Reading** | A specific form of the text in a witness or edition. | A token; an occurrence. |
| **Variant reading** | A reading recorded outside the main token stream (e.g. two G4151 cases in TAGNT's variants column). | An edition reading; an occurrence. |
| **Coverage** | Which verses a witness actually preserves. | A claim that a witness lacks a reading. |
| **Lacuna** | A missing portion of a witness. | Evidence that the witness omitted a word. |
| **Absence claim** | A statement that a witness does not contain a reading. Requires coverage; otherwise it is invalid. | A lacuna, which is missing evidence. |

---

## Alignment

| Term | Meaning | Not to be confused with |
|---|---|---|
| **Normalisation** | Reducing a surface to a comparable form: NFD, strip accents/points, fold final forms/sigma, strip punctuation. | Translation; lemmatisation. |
| **Token alignment** | The STEPBible ↔ Macula mapping, per verse, to give each occurrence a Macula clause. | Witness alignment. |
| **Witness alignment** | The P3 mapping of manuscript words onto base-text positions. Harder: fragmentary text, unparsed spellings, versification differences. | Token alignment. |
| **Sequence alignment** | The generic dynamic-programming algorithm used inside token and witness alignment. | A theological or textual-critical judgement. |
| **Alignment confidence** | Token alignment: share of STEPBible tokens that found a Macula counterpart. Witness alignment: share of tokens accounted for on both sides. | Definition confidence; model confidence. |
| **Alignment method** | Token alignment: `macula`, `nearest`, `sentence_only`, `unmapped`. Witness alignment: `aligned`, `gap`, `absent`, `lacuna`, `excluded`, `not_covered`. | The window source. |
| **Excluded alignment** | A witness alignment below the confidence threshold. It is stored and counted, never silently used. | A missing witness; a lacuna. |
| **Context source** | How the passage was built: `macula` (clause units) or `fallback` (±3 verses). | The alignment method. |
| **Fallback** | A ±3-verse window used when no Macula mapping exists. | A low-confidence alignment that still has a clause. |
| **Nomina sacra** | Abbreviated divine names in manuscripts, e.g. `=πνσ` for πνεῦμα. CNTR marks them with `=`. | A variant reading. |
| **MES** | CNTR's Manuscript Encoding Specification: glyphs for breaks, lacunae, corrections and supplied words. | A plain-text transcription. |
| **Text-Fabric / oslots** | The ETCBC data format used for DSS. `oslots` records which signs belong to each line, scroll and word; it is how a DSS word finds its scroll. | A relational database schema. |

---

## Interpretation

| Term | Meaning | Not to be confused with |
|---|---|---|
| **Inductive cluster** | A group of occurrences formed from distributional features with the editorial labels withheld. | The editorial G/H/I/J split. |
| **Emergent definition** | A usage pattern the analysts infer from the clusters, not a lexicon entry. | A dictionary definition; a translation gloss. |
| **Editorial comparison** | The post-hoc comparison of induced clusters with the G/H/I/J split and the translation tradition. | Using the labels as inputs. |
| **Provenance** | The tag on a definition saying where it came from: `induced`, `editorial_comparison`, or `consultation`. | The source file of a token. |
| **Synthesis** | The stage that turns findings into candidate definitions. | Verification. |
| **Verification** | The independent red-team stage, run on a different model family. | Synthesis; consultation. |
| **Consultation** | The bounded, asynchronous AG2 debate about a specific question, written back to the blackboard. | Verification; ordinary analysis. |
| **Blackboard** | The store of questions, findings, consultations and decisions for one run. The source of truth. | A message queue; the SQLite corpus. |
| **Blackboard entry** | One record with `kind`, `status`, `owner`, lease, author and payload. Findings and decisions are resolved on write; questions stay open. | A chat message; a corpus row. |
| **Lease** | A timed claim on an entry. A live lease blocks duplicate work; an expired lease returns the entry to `open`. | Ownership forever; a lock that never expires. |
| **Prepared run** | The frozen directory written by `ss prepare-run`: spec, packs, prompts, hashes and an empty blackboard. | A driver run; a corpus build. |
| **Run manifest** | `run.json`: the spec and spec hash, packs hash, pack summaries and prompt records. | A result; a blackboard entry. |
| **Prompt hash** | The SHA-256 of a rendered prompt, recorded so a run can be reproduced exactly. | A model version; a prompt's meaning. |
| **Analyst input** | The contract one analyst receives: run ID, pack, spec, passages, occurrences, instructions and the rendered prompt. | The whole corpus; another pack. |
| **Fake driver** | A deterministic offline driver that uses the canned fake LLM and never opens a socket. | A real driver; a model. |
| **MCP server** | The JSON-RPC tool boundary exposing corpus queries and blackboard read/write to external agents. | A driver; the corpus database itself. |

---

## Orchestration

| Term | Meaning | Not to be confused with |
|---|---|---|
| **Spine** | The framework-agnostic code: config, contracts, ingestion, store, context, blackboard, prompts, budget. | A driver; a run. |
| **Driver** | The control-flow layer for stages 2–4: scripted, LangGraph, CrewAI, OpenHands, Temporal. AG2 is a shared consultation service, not a driver. | The spine; a model. |
| **Model profile** | A named endpoint and credential, e.g. `deepseek-flash`, `gemini-flash`. | A driver; a role. |
| **Role** | What a model is doing: analyst, synthesiser, verifier, consultant. | A model profile. |
| **Run** | One prepared study executed by one driver. | A build; a pack. |
| **Artefact** | A persisted output of a stage or run (`result.json`, findings, passages). | The raw corpus. |
