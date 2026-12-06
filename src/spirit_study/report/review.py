"""Generate a self-contained HTML review of context windows."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

REF_RE = re.compile(r"^(\S+)\s+(\d+):(\d+)!")
MACULA_REF = re.compile(r"^(\S+)\s+(\d+):(\d+)(?:!\d+)?$")
STEPBIBLE_REF = re.compile(r"^(\S+)\.(\d+)\.(\d+)$")

SENSE_NOTES = [
    {"label": "H7307G", "text": "spirit — the divine or animating spirit"},
    {"label": "H7307H", "text": "breath / wind — physical breath or moving air"},
    {"label": "H7307I", "text": "side — architectural or topographical use (subdivision 3)"},
    {"label": "H7307J", "text": "temper — disposition or frame of mind (subdivision 4)"},
    {"label": "H7308", "text": "spirit — Aramaic cognate, no subdivision"},
    {"label": "G4151G", "text": "spirit — the divine Spirit"},
    {"label": "G4151H", "text": "breath / wind — physical breath or wind"},
]

METHOD_NOTES = {
    "macula": "Direct match: the occurrence aligned to a Macula token in its verse.",
    "nearest": "Nearest match: the occurrence did not align, so the closest aligned token in the verse was used; confidence is halved.",
    "sentence_only": "Sentence fallback: no token in the verse aligned, so the verse's Macula sentence was used; confidence is zero.",
    "unmapped": "No mapping: the window falls back to ±3 verses around the occurrence.",
}

CONTEXT_NOTES = {
    "macula": "Clause-unit window: expanded outward from the focus clause, balanced on both sides.",
    "fallback": "Verse fallback: a ±3-verse window built from the STEPBible text.",
}

OCCURRENCE_SQL = """
SELECT t.occ_key, t.corpus, t.book, t.chapter, t.verse, t.word, t.ref,
       t.surface, t.transliteration, t.gloss, t.morphology,
       t.strong_base, t.strong_disambig, t.normalized,
       tc.clause_id, tc.confidence, tc.method, tc.macula_rowid,
       op.passage_id, p.start_ref, p.end_ref, p.token_count,
       p.context_source, p.first_rowid, p.last_rowid, p.text
FROM token t
JOIN occurrence_passage op ON op.occ_key = t.occ_key
JOIN passage p ON p.id = op.passage_id
LEFT JOIN token_clause tc ON tc.occ_key = t.occ_key
WHERE (t.corpus = 'hebrew_ot' AND t.strong_base IN ('H7307', 'H7308'))
   OR (t.corpus = 'greek_nt' AND t.strong_base = 'G4151')
ORDER BY t.corpus, t.book, t.chapter, t.verse, t.word
"""


def _parse_ref(value: str) -> tuple[str, int, int] | None:
    """Parse a Macula or STEPBible reference into a book, chapter and verse."""
    macula = MACULA_REF.match(value)
    if macula is not None:
        return macula.group(1), int(macula.group(2)), int(macula.group(3))
    stepbible = STEPBIBLE_REF.match(value)
    if stepbible is not None:
        return stepbible.group(1), int(stepbible.group(2)), int(stepbible.group(3))
    return None


def _org_verses(
    connection: sqlite3.Connection,
    book: str,
    start_ref: str,
    end_ref: str,
    first_rowid: int | None,
    last_rowid: int | None,
) -> list[tuple[str, int, int]]:
    """Return the original-language verses covered by a passage."""
    start = _parse_ref(start_ref)
    end = _parse_ref(end_ref)
    if start is None or end is None:
        return []
    if first_rowid is not None and last_rowid is not None:
        rows = connection.execute(
            """
            SELECT DISTINCT chapter, verse FROM macula_token
            WHERE rowid BETWEEN ? AND ?
            ORDER BY chapter, verse
            """,
            (first_rowid, last_rowid),
        ).fetchall()
        return [(book, int(row["chapter"]), int(row["verse"])) for row in rows]
    return [
        (book, start[1], verse)
        for verse in range(max(1, start[2]), max(1, end[2]) + 1)
    ]


def _web_verses(
    connection: sqlite3.Connection,
    book: str,
    start_ref: str,
    end_ref: str,
    translation: str,
    first_rowid: int | None = None,
    last_rowid: int | None = None,
) -> list[list[object]]:
    """Return WEB verses covering the passage range, mapped through versification."""
    from spirit_study.ingest.versification import to_english

    seen: set[tuple[str, int, int]] = set()
    verses: list[list[object]] = []
    for org_book, chapter, verse in _org_verses(
        connection, book, start_ref, end_ref, first_rowid, last_rowid
    ):
        english_book, english_chapter, english_verse = to_english(
            connection, org_book, chapter, verse
        )
        if english_verse == 0:
            continue
        key = (english_book, english_chapter, english_verse)
        if key in seen:
            continue
        seen.add(key)
        row = connection.execute(
            """
            SELECT text FROM verse_text
            WHERE translation = ? AND book = ? AND chapter = ? AND verse = ?
            """,
            (translation, english_book, english_chapter, english_verse),
        ).fetchone()
        if row is None:
            row = connection.execute(
                """
                SELECT text FROM verse_text
                WHERE translation = ? AND book = ? AND chapter = ? AND verse = ?
                """,
                (translation, org_book, chapter, verse),
            ).fetchone()
        if row is not None:
            verses.append([english_chapter, english_verse, row["text"]])
    return verses


def _passage_payload(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
    translation: str,
) -> dict[str, object]:
    """Build one passage payload, including tokens and WEB verses."""
    if row["first_rowid"] is not None and row["last_rowid"] is not None:
        tokens = connection.execute(
            """
            SELECT rowid, ref, surface FROM macula_token
            WHERE rowid BETWEEN ? AND ?
            ORDER BY rowid
            """,
            (row["first_rowid"], row["last_rowid"]),
        ).fetchall()
        token_rows = [[t["rowid"], t["ref"], t["surface"]] for t in tokens]
    else:
        token_rows = [[None, "", part] for part in str(row["text"]).split()]
    return {
        "s": row["start_ref"],
        "e": row["end_ref"],
        "n": row["token_count"],
        "src": row["context_source"],
        "t": token_rows,
        "w": _web_verses(
            connection,
            row["book"],
            row["start_ref"],
            row["end_ref"],
            translation,
            row["first_rowid"],
            row["last_rowid"],
        ),
    }


def build_payload(connection: sqlite3.Connection, translation: str = "WEB") -> dict[str, object]:
    """Build the JSON payload embedded in the review page."""
    rows = connection.execute(OCCURRENCE_SQL).fetchall()
    occurrences: list[dict[str, object]] = []
    passages: dict[str, dict[str, object]] = {}
    books: set[str] = set()
    methods: set[str] = set()
    senses: set[str] = set()

    for row in rows:
        books.add(row["book"])
        methods.add(row["method"] or "unmapped")
        if row["strong_disambig"]:
            senses.add(row["strong_disambig"])
        passage_id = row["passage_id"]
        if passage_id not in passages:
            passages[passage_id] = _passage_payload(connection, row, translation)
        occurrences.append(
            {
                "k": row["occ_key"],
                "r": row["ref"],
                "c": row["corpus"],
                "b": row["book"],
                "ch": row["chapter"],
                "v": row["verse"],
                "s": row["surface"],
                "tr": row["transliteration"],
                "g": row["gloss"],
                "m": row["morphology"],
                "st": row["strong_base"],
                "se": row["strong_disambig"],
                "cl": row["clause_id"],
                "cf": row["confidence"],
                "me": row["method"],
                "p": passage_id,
                "fr": row["macula_rowid"],
            }
        )

    return {
        "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "translation": translation,
        "occurrences": occurrences,
        "passages": passages,
        "books": sorted(books),
        "methods": sorted(methods),
        "senses": sorted(senses),
        "sense_notes": SENSE_NOTES,
        "method_notes": METHOD_NOTES,
        "context_notes": CONTEXT_NOTES,
    }


def generate_review(
    connection: sqlite3.Connection,
    output_path: Path,
    translation: str = "WEB",
) -> dict[str, object]:
    """Write the self-contained review page and return summary statistics."""
    payload = build_payload(connection, translation)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", data).replace("__GENERATED__", str(payload["generated"]))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return {
        "path": str(output_path),
        "occurrences": len(payload["occurrences"]),
        "passages": len(payload["passages"]),
        "bytes": len(html.encode("utf-8")),
    }


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spirit Study · Context Review</title>
<style>
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; }
body { font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
       background: #f6f3ec; color: #1f2328; display: flex; flex-direction: column; }
header { padding: 14px 20px; border-bottom: 1px solid #e2dccf; background: #fffdf8; }
h1 { font-size: 16px; margin: 0; letter-spacing: .02em; }
.sub { font-size: 12px; color: #6b7280; margin-top: 4px; }
.layout { display: flex; flex: 1; min-height: 0; }
aside { width: 380px; min-width: 300px; border-right: 1px solid #e2dccf;
        display: flex; flex-direction: column; min-height: 0; background: #fffdf8; }
.filters { padding: 12px; border-bottom: 1px solid #eee7d8; }
input, select { width: 100%; padding: 7px 9px; border: 1px solid #d9d2c3; border-radius: 6px;
                background: #fff; font: inherit; font-size: 13px; }
.row { display: flex; gap: 8px; margin-top: 8px; }
.row > * { flex: 1; }
.count { font-size: 12px; color: #6b7280; margin-top: 8px; }
.legend { border-bottom: 1px solid #eee7d8; padding: 0 12px 10px; font-size: 12px; }
.legend summary { cursor: pointer; color: #8a5a2b; font-weight: 600; padding: 8px 0; }
.legend table { width: 100%; border-collapse: collapse; margin: 4px 0 10px; }
.legend td { vertical-align: top; padding: 3px 4px; border-bottom: 1px solid #f3eee2; }
.legend td:first-child { white-space: nowrap; width: 1%; }
.legend code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; }
.legend h4 { margin: 8px 0 2px; font-size: 11px; text-transform: uppercase;
             letter-spacing: .06em; color: #6b7280; }
#list { list-style: none; margin: 0; padding: 0; overflow: auto; flex: 1; }
.item { padding: 10px 14px; border-bottom: 1px solid #f0ebdf; cursor: pointer; }
.item:hover { background: #fbf7ee; }
.item.active { background: #f3e9d6; border-left: 3px solid #8a5a2b; }
.ref { font-size: 13px; font-weight: 600; }
.word { font-size: 19px; margin: 2px 0; font-family: "Cardo", "SBL Hebrew", "Times New Roman", serif; }
.gloss { font-size: 12px; }
.muted { color: #6b7280; font-weight: 400; }
.badge { display: inline-block; font-size: 11px; padding: 1px 6px; border-radius: 999px;
         background: #efe7d6; color: #6b4a24; vertical-align: middle; }
main { flex: 1; overflow: auto; padding: 24px 28px; }
.empty { color: #6b7280; }
.detail h2 { margin: 0 0 4px; font-size: 20px; }
.meta { display: flex; flex-wrap: wrap; gap: 8px 14px; font-size: 12px; color: #4b5563; margin: 8px 0 18px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 22px; }
@media (max-width: 1000px) { .grid { grid-template-columns: 1fr; } aside { width: 320px; } }
.card { background: #fff; border: 1px solid #e6dfd0; border-radius: 10px; padding: 16px 18px; }
.card h3 { margin: 0 0 10px; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #8a5a2b; }
.passage { font-family: "Cardo", "SBL Hebrew", "Times New Roman", serif; font-size: 21px; line-height: 1.9; }
.passage.hebrew { direction: rtl; text-align: right; }
.passage.greek { direction: ltr; }
.token { padding: 1px; border-radius: 3px; }
.token.mark { background: #ffe08a; box-shadow: 0 0 0 2px #ffe08a; }
.web-verse { font-family: Georgia, "Times New Roman", serif; font-size: 15px; line-height: 1.65; margin-bottom: 10px; }
.vnum { font-family: ui-sans-serif, system-ui, sans-serif; font-size: 11px; color: #8a5a2b;
        font-weight: 600; margin-right: 6px; vertical-align: super; }
.note { font-size: 12px; color: #6b7280; margin-top: 12px; }
</style>
</head>
<body>
<header>
  <h1>Spirit Study · Context Review</h1>
  <div class="sub">Original-language clause windows with WEB orientation text · generated __GENERATED__</div>
</header>
<div class="layout">
  <aside>
    <div class="filters">
      <input id="search" placeholder="Search reference, word, gloss, context…" autocomplete="off">
      <div class="row">
        <select id="corpus">
          <option value="">All corpora</option>
          <option value="hebrew_ot">Hebrew</option>
          <option value="greek_nt">Greek</option>
        </select>
        <select id="book"></select>
      </div>
      <div class="row">
        <select id="method"></select>
        <select id="sense"></select>
      </div>
      <div id="count" class="count"></div>
    </div>
    <details class="legend">
      <summary>Key · senses &amp; methods</summary>
      <div id="legend-body"></div>
    </details>
    <ul id="list"></ul>
  </aside>
  <main id="detail"><div class="empty">Select an occurrence</div></main>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const state = { q: '', corpus: '', book: '', method: '', sense: '', selected: null };
const $ = (id) => document.getElementById(id);

function fill(id, values, label) {
  $(id).innerHTML = '<option value="">' + label + '</option>' +
    values.map((v) => '<option value="' + v + '">' + v + '</option>').join('');
}
fill('book', D.books, 'All books');
fill('method', D.methods, 'All methods');
fill('sense', D.senses, 'All senses');

function senseLabel(o) { return o.st + (o.se || ''); }
function senseText(o) {
  const found = (D.sense_notes || []).find((x) => x.label === senseLabel(o));
  return found ? found.text : 'No editorial subdivision';
}
function methodText(o) { return (D.method_notes || {})[o.me] || ''; }
function contextText(src) { return (D.context_notes || {})[src] || ''; }

function renderLegend() {
  const senseRows = (D.sense_notes || []).map((x) =>
    '<tr><td><span class="badge">' + esc(x.label) + '</span></td><td>' + esc(x.text) + '</td></tr>'
  ).join('');
  const methodRows = Object.entries(D.method_notes || {}).map(([k, v]) =>
    '<tr><td><code>' + esc(k) + '</code></td><td>' + esc(v) + '</td></tr>'
  ).join('');
  const contextRows = Object.entries(D.context_notes || {}).map(([k, v]) =>
    '<tr><td><code>' + esc(k) + '</code></td><td>' + esc(v) + '</td></tr>'
  ).join('');
  $('legend-body').innerHTML =
    '<h4>Sense letters</h4><table>' + senseRows + '</table>' +
    '<h4>Alignment method</h4><table>' + methodRows + '</table>' +
    '<h4>Window source</h4><table>' + contextRows + '</table>' +
    '<p class="note">Confidence is the share of tokens in the verse that aligned to Macula. ' +
    'A direct match keeps that value; “nearest” halves it; “sentence_only” sets it to zero.</p>';
}
renderLegend();

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

function haystack(o) {
  const p = D.passages[o.p] || { t: [], w: [] };
  return [o.r, o.s, o.g, o.st, o.tr, o.me, o.b,
    p.t.map((x) => x[2]).join(' '), p.w.map((x) => x[2]).join(' ')].join(' ').toLowerCase();
}

for (const o of D.occurrences) { o._h = haystack(o); }

function filtered() {
  const q = state.q.toLowerCase();
  return D.occurrences.filter((o) =>
    (!state.corpus || o.c === state.corpus) &&
    (!state.book || o.b === state.book) &&
    (!state.method || o.me === state.method) &&
    (!state.sense || o.se === state.sense) &&
    (!q || o._h.includes(q))
  );
}

function renderList() {
  const items = filtered();
  $('count').textContent = items.length + ' of ' + D.occurrences.length + ' occurrences';
  const list = $('list');
  list.innerHTML = '';
  const frag = document.createDocumentFragment();
  for (const o of items) {
    const li = document.createElement('li');
    li.className = 'item' + (state.selected === o.k ? ' active' : '');
    li.innerHTML =
      '<div class="ref">' + o.b + ' ' + o.ch + ':' + o.v +
      ' <span class="muted">' + (o.c === 'hebrew_ot' ? 'HB' : 'Gk') + '</span></div>' +
      '<div class="word">' + esc(o.s) + ' <span class="badge" title="' + esc(senseText(o)) +
      '">' + esc(senseLabel(o)) + '</span></div>' +
      '<div class="gloss muted">' + esc(o.g || '') + '</div>';
    li.onclick = () => { state.selected = o.k; renderList(); renderDetail(o); };
    frag.appendChild(li);
  }
  list.appendChild(frag);
}

function renderDetail(o) {
  const p = D.passages[o.p];
  let highlighted = false;
  const tokens = (p.t || []).map((t) => {
    const isFocus = o.fr ? t[0] === o.fr : (!highlighted && t[2] === o.s);
    if (isFocus) highlighted = true;
    return '<span class="token' + (isFocus ? ' mark' : '') + '">' + esc(t[2]) + '</span>';
  }).join(' ');
  const web = (p.w || []).map((w) =>
    '<div class="web-verse"><span class="vnum">' + w[0] + ':' + w[1] + '</span>' + esc(w[2]) + '</div>'
  ).join('') || '<div class="note">No WEB text found for this range.</div>';
  $('detail').innerHTML =
    '<div class="detail">' +
      '<h2>' + o.b + ' ' + o.ch + ':' + o.v + ' <span class="muted">· ' + esc(o.s) + '</span></h2>' +
      '<div class="meta">' +
        '<span class="badge" title="' + esc(senseText(o)) + '">' + esc(senseLabel(o)) + '</span>' +
        '<span>' + esc(o.tr || '') + '</span>' +
        '<span>' + esc(o.m || '') + '</span>' +
        '<span>gloss: ' + esc(o.g || '—') + '</span>' +
        '<span title="' + esc(methodText(o)) + '">' + Math.round((o.cf || 0) * 100) +
        '% · ' + esc(o.me || '—') + '</span>' +
        '<span title="' + esc(contextText(p.src)) + '">' + p.n + ' tokens · ' + esc(p.src) + '</span>' +
        '<span>' + esc(p.s) + ' → ' + esc(p.e) + '</span>' +
      '</div>' +
      '<div class="grid">' +
        '<section class="card"><h3>Original context</h3>' +
          '<div class="passage ' + (o.c === 'hebrew_ot' ? 'hebrew' : 'greek') + '">' + tokens + '</div>' +
        '</section>' +
        '<section class="card"><h3>World English Bible <span class="muted">(orientation only)</span></h3>' +
          web +
          '<div class="note">The WEB is public domain and is shown only to orient a human reader. ' +
          'The original-language text and its clause structure are the evidence.</div>' +
        '</section>' +
      '</div>' +
    '</div>';
}

$('search').oninput = (e) => { state.q = e.target.value; renderList(); };
$('corpus').onchange = (e) => { state.corpus = e.target.value; renderList(); };
$('book').onchange = (e) => { state.book = e.target.value; renderList(); };
$('method').onchange = (e) => { state.method = e.target.value; renderList(); };
$('sense').onchange = (e) => { state.sense = e.target.value; renderList(); };

renderList();
if (D.occurrences.length) {
  state.selected = D.occurrences[0].k;
  renderDetail(D.occurrences[0]);
  renderList();
}
</script>
</body>
</html>
"""
