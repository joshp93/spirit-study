"""HTML template for the self-contained corpus and run review page."""

# ruff: noqa: E501

from __future__ import annotations

import json
from typing import Any


def render_page(payload: dict[str, Any]) -> str:
    """Embed a payload into the review page template."""
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data).replace("__GENERATED__", str(payload["generated"]))


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spirit Study · Review</title>
<style>
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; }
body { font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
       background: #f6f3ec; color: #1f2328; display: flex; flex-direction: column; }
header { padding: 14px 20px; border-bottom: 1px solid #e2dccf; background: #fffdf8;
         display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.titles { flex: 1; min-width: 220px; }
h1 { font-size: 16px; margin: 0; letter-spacing: .02em; }
.sub { font-size: 12px; color: #6b7280; margin-top: 4px; }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.tabs button { font: inherit; font-size: 12px; padding: 6px 10px; border: 1px solid transparent;
               border-radius: 6px; background: transparent; color: #6b7280; cursor: pointer; }
.tabs button:hover { background: #fbf7ee; }
.tabs button.active { background: #f3e9d6; color: #6b4a24; border-color: #e2d6bf; }
.tabs button:disabled { opacity: .4; cursor: not-allowed; }
.runbar { display: none; gap: 8px; align-items: center; padding: 10px 20px;
          border-bottom: 1px solid #e2dccf; background: #fffdf8; flex-wrap: wrap; }
.runbar.visible { display: flex; }
input, select { width: 100%; padding: 7px 9px; border: 1px solid #d9d2c3; border-radius: 6px;
                background: #fff; font: inherit; font-size: 13px; }
.runbar input { flex: 1; min-width: 220px; }
.runbar select { width: auto; min-width: 160px; max-width: 360px; }
.view { display: none; flex: 1; min-height: 0; overflow: hidden; }
.view.active { display: flex; }
#view-corpus { flex-direction: column; }
#view-corpus .layout { flex: 1; min-height: 0; }
#view-findings, #view-consult { flex-direction: row; }
#view-synthesis { flex-direction: column; overflow: auto; }
#synth-body { padding: 24px 28px; max-width: 1120px; width: 100%; }
.layout { display: flex; flex: 1; min-height: 0; }
aside { width: 380px; min-width: 300px; border-right: 1px solid #e2dccf;
        display: flex; flex-direction: column; min-height: 0; background: #fffdf8; }
.filters { padding: 12px; border-bottom: 1px solid #eee7d8; }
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
#list, #find-list, #consult-list { list-style: none; margin: 0; padding: 0; overflow: auto; flex: 1; }
.item { padding: 10px 14px; border-bottom: 1px solid #f0ebdf; cursor: pointer; }
.item:hover { background: #fbf7ee; }
.item.active { background: #f3e9d6; border-left: 3px solid #8a5a2b; }
.ref { font-size: 13px; font-weight: 600; }
.claim { font-size: 12px; color: #3f4650; margin-top: 3px; line-height: 1.45; }
.word { font-size: 19px; margin: 2px 0; font-family: "Cardo", "SBL Hebrew", "Times New Roman", serif; }
.gloss { font-size: 12px; }
.muted { color: #6b7280; font-weight: 400; }
.badge { display: inline-block; font-size: 11px; padding: 1px 6px; border-radius: 999px;
         background: #efe7d6; color: #6b4a24; vertical-align: middle; font-weight: 500; }
.badge.ok { background: #e3f0e3; color: #286b2e; }
.badge.warn { background: #f8ecc9; color: #7a5a12; }
.badge.bad { background: #f6dede; color: #8a2b2b; }
main { flex: 1; overflow: auto; padding: 24px 28px; }
.empty { color: #6b7280; }
.detail h2 { margin: 0 0 4px; font-size: 20px; }
.detail h4 { margin: 16px 0 6px; font-size: 12px; text-transform: uppercase;
             letter-spacing: .06em; color: #6b7280; }
.meta { display: flex; flex-wrap: wrap; gap: 8px 14px; font-size: 12px; color: #4b5563; margin: 8px 0 18px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 22px; }
@media (max-width: 1000px) { .grid { grid-template-columns: 1fr; } aside { width: 320px; } }
.card { background: #fff; border: 1px solid #e6dfd0; border-radius: 10px; padding: 16px 18px; }
.card + .card { margin-top: 12px; }
.card h3 { margin: 0 0 10px; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #8a5a2b; }
.card h4 { margin: 14px 0 6px; font-size: 11px; text-transform: uppercase;
           letter-spacing: .06em; color: #6b7280; }
.passage { font-family: "Cardo", "SBL Hebrew", "Times New Roman", serif; font-size: 21px; line-height: 1.9; }
.passage.hebrew { direction: rtl; text-align: right; }
.passage.greek { direction: ltr; }
.token { padding: 1px; border-radius: 3px; }
.token.mark { background: #ffe08a; box-shadow: 0 0 0 2px #ffe08a; }
.web-verse { font-family: Georgia, "Times New Roman", serif; font-size: 15px; line-height: 1.65; margin-bottom: 10px; }
.vnum { font-family: ui-sans-serif, system-ui, sans-serif; font-size: 11px; color: #8a5a2b;
        font-weight: 600; margin-right: 6px; vertical-align: super; }
.note { font-size: 12px; color: #6b7280; margin-top: 12px; }
.statement { font-size: 15px; line-height: 1.65; margin: 8px 0 12px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 10px; align-items: center; }
.chip { display: inline-block; font: inherit; font-size: 11px; padding: 2px 8px;
        border: 1px solid #e2d6bf; border-radius: 999px; background: #fbf7ee;
        color: #6b4a24; cursor: pointer; line-height: 1.6; }
.chip:hover { background: #f3e9d6; }
.chip.static { cursor: default; }
.section-title { font-size: 13px; text-transform: uppercase; letter-spacing: .08em;
                 color: #8a5a2b; margin: 28px 0 10px; }
.checks { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }
.checks th { text-align: left; font-size: 10px; text-transform: uppercase; letter-spacing: .06em;
             color: #6b7280; padding: 5px 6px; border-bottom: 1px solid #e6dfd0; }
.checks td { text-align: left; vertical-align: top; padding: 6px; border-bottom: 1px solid #f0ebdf; }
.message { border-left: 3px solid #d9c9a8; padding: 8px 12px; margin: 8px 0; background: #fffdf8; }
.message .speaker { font-size: 11px; text-transform: uppercase; letter-spacing: .06em;
                    color: #8a5a2b; font-weight: 600; }
.message .content { white-space: pre-wrap; font-size: 13px; line-height: 1.5; margin-top: 3px; }
pre { white-space: pre-wrap; font-size: 12px; }
.toast { position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%);
         background: #1f2328; color: #fff; padding: 8px 14px; border-radius: 6px;
         font-size: 13px; opacity: 0; pointer-events: none; transition: opacity .2s; z-index: 10; }
.toast.visible { opacity: 1; }
</style>
</head>
<body>
<header>
  <div class="titles">
    <h1>Spirit Study · Review</h1>
    <div class="sub">Corpus context and run blackboard · generated __GENERATED__</div>
  </div>
  <nav class="tabs" id="tabs">
    <button data-view="corpus" class="active">Corpus</button>
    <button data-view="findings" disabled>Analyst findings</button>
    <button data-view="synthesis" disabled>Synthesis</button>
    <button data-view="consult" disabled>Consultation panel</button>
  </nav>
</header>
<div class="runbar" id="runbar">
  <select id="run-select"></select>
  <select id="pack-select"></select>
  <input id="run-search" placeholder="Search findings, questions, evidence…" autocomplete="off">
  <span id="run-meta" class="count"></span>
</div>
<div id="view-corpus" class="view active">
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
</div>
<div id="view-findings" class="view">
  <aside>
    <div class="filters">
      <div class="row">
        <select id="find-confidence">
          <option value="">All confidence</option>
          <option value="high">high</option>
          <option value="medium">medium</option>
          <option value="low">low</option>
        </select>
        <select id="find-cited">
          <option value="">All findings</option>
          <option value="yes">Cited by final</option>
          <option value="no">Not cited by final</option>
        </select>
      </div>
      <div class="row"><select id="find-analyst"></select></div>
      <div id="find-count" class="count"></div>
    </div>
    <ul id="find-list"></ul>
  </aside>
  <main id="find-detail"><div class="empty">Select a finding</div></main>
</div>
<div id="view-synthesis" class="view">
  <div id="synth-body"><div class="empty">Select a run</div></div>
</div>
<div id="view-consult" class="view">
  <aside>
    <div class="filters">
      <div class="row">
        <select id="consult-status">
          <option value="">All statuses</option>
          <option value="open">open</option>
          <option value="investigating">investigating</option>
          <option value="resolved">resolved</option>
          <option value="abandoned">abandoned</option>
        </select>
        <select id="consult-complexity">
          <option value="">All complexity</option>
          <option value="high">high</option>
          <option value="medium">medium</option>
          <option value="low">low</option>
        </select>
      </div>
      <div id="consult-count" class="count"></div>
    </div>
    <ul id="consult-list"></ul>
  </aside>
  <main id="consult-detail"><div class="empty">Select a question</div></main>
</div>
<div id="toast" class="toast"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const RUNS = D.runs || [];
const state = {
  view: RUNS.length ? 'findings' : 'corpus',
  run: 0, pack: '', rq: '',
  selected: null,
  corpus: '', book: '', method: '', sense: '', q: '',
  finding: null, question: null,
  findConfidence: '', findAnalyst: '', findCited: '',
  consultStatus: '', consultComplexity: ''
};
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

function clip(s, n) {
  const value = String(s == null ? '' : s);
  return value.length > n ? value.slice(0, n - 1) + '…' : value;
}
function badge(text, cls) {
  return '<span class="badge ' + (cls || '') + '">' + esc(text) + '</span>';
}
function pct(value) { return Math.round((Number(value) || 0) * 100) + '%'; }
function when(value) { return value ? String(value).replace('T', ' ').slice(0, 16) : '—'; }
function statusClass(status) {
  return status === 'resolved' ? 'ok' : status === 'abandoned' ? 'bad' :
    status === 'open' ? 'warn' : '';
}
function confidenceClass(value) {
  return value === 'high' ? 'ok' : value === 'low' ? 'bad' : 'warn';
}
function toast(text) {
  const el = $('toast');
  el.textContent = text;
  el.classList.add('visible');
  setTimeout(() => el.classList.remove('visible'), 2600);
}
function fillSelect(id, values, label, selected) {
  const el = $(id);
  if (!el) return;
  el.innerHTML = '<option value="">' + esc(label) + '</option>' +
    values.map((v) => '<option value="' + esc(v) + '">' + esc(v) + '</option>').join('');
  el.value = selected && values.includes(selected) ? selected : '';
}

function currentRun() { return RUNS[state.run] || null; }

function fillRunOptions() {
  const el = $('run-select');
  el.innerHTML = RUNS.map((r, i) =>
    '<option value="' + i + '">' +
    esc((r.driver || 'unassembled') + ' · ' + r.run_id + ' · ' + r.path) +
    '</option>'
  ).join('');
  el.value = String(Math.min(state.run, Math.max(0, RUNS.length - 1)));
}

function fillPackOptions() {
  const run = currentRun();
  const packs = run ? run.packs : [];
  const el = $('pack-select');
  el.innerHTML = '<option value="">All packs</option>' + packs.map((p) =>
    '<option value="' + esc(p.id) + '">' + esc(p.id) + ' · ' + p.occurrences + ' occurrences</option>'
  ).join('');
  if (!packs.some((p) => p.id === state.pack)) state.pack = '';
  el.value = state.pack;
  el.disabled = packs.length === 0;
}

function updateTabs() {
  const run = currentRun();
  const counts = {
    findings: run ? run.findings.length : 0,
    synthesis: run ? run.definitions.length : 0,
    consult: run ? run.questions.length : 0
  };
  const labels = {
    findings: 'Analyst findings', synthesis: 'Synthesis', consult: 'Consultation panel'
  };
  for (const name of Object.keys(labels)) {
    const button = document.querySelector('#tabs button[data-view="' + name + '"]');
    button.disabled = !run;
    button.textContent = labels[name] + (run ? ' (' + counts[name] + ')' : '');
  }
}

function renderRunMeta() {
  const run = currentRun();
  if (!run) return;
  const parts = [
    run.driver || 'not assembled', run.run_id, run.occurrences + ' occurrences',
    run.packs.length + ' packs'
  ];
  if (run.usage) {
    parts.push(run.usage.calls + ' calls');
    parts.push('$' + Number(run.usage.estimated_cost_usd || 0).toFixed(4));
  }
  $('run-meta').textContent = parts.join(' · ');
}

function setView(name, silent) {
  state.view = name;
  document.querySelectorAll('.view').forEach((view) =>
    view.classList.toggle('active', view.id === 'view-' + name)
  );
  document.querySelectorAll('#tabs button').forEach((button) =>
    button.classList.toggle('active', button.dataset.view === name)
  );
  const showBar = name !== 'corpus' && !!currentRun();
  $('runbar').classList.toggle('visible', showBar);
  if (!silent && name !== 'corpus') renderRunView();
}

function renderRunView() {
  renderRunMeta();
  if (state.view === 'findings') renderFindings();
  else if (state.view === 'synthesis') renderSynthesis();
  else if (state.view === 'consult') renderConsultations();
}

function hayFinding(f) {
  return [f.finding_id, f.analyst, f.claim, f.confidence, f.method,
    (f.packs || []).join(' '), (f.caveats || []).join(' '),
    (f.evidence || []).map((e) => (e.ref || '') + ' ' + (e.quote || '')).join(' ')
  ].join(' ').toLowerCase();
}

function findingMatches(f) {
  if (state.pack && !(f.packs || []).includes(state.pack)) return false;
  if (state.findConfidence && f.confidence !== state.findConfidence) return false;
  if (state.findAnalyst && f.analyst !== state.findAnalyst) return false;
  if (state.findCited === 'yes' && !f.cited) return false;
  if (state.findCited === 'no' && f.cited) return false;
  return !state.rq || hayFinding(f).includes(state.rq.toLowerCase());
}

function evidenceHtml(evidence) {
  const items = (evidence || []).map((item) => {
    const kind = item.kind || 'evidence';
    const ref = item.ref || '';
    const quote = item.quote
      ? ' <span class="muted">“' + esc(item.quote) + '”</span>' : '';
    if (kind === 'occurrence') {
      return '<button class="chip" data-occ="' + esc(ref) +
        '" onclick="openOccurrence(this.dataset.occ)">' + esc(kind) + ' · ' +
        esc(ref) + '</button>' + quote;
    }
    return '<span class="chip static">' + esc(kind) + ' · ' + esc(ref) +
      '</span>' + quote;
  }).join(' ');
  return items || '<span class="note">No evidence refs.</span>';
}

function findingDetail(f) {
  const run = currentRun();
  const citedBy = (run.definitions || []).filter((d) =>
    (d.supporting_findings || []).includes(f.finding_id)
  );
  const caveats = (f.caveats || []).length
    ? '<h4>Caveats</h4><ul>' + f.caveats.map((c) =>
        '<li>' + esc(c) + '</li>').join('') + '</ul>'
    : '';
  const stats = Object.keys(f.stats || {}).length
    ? '<details><summary>Stats</summary><pre>' +
      esc(JSON.stringify(f.stats, null, 2)) + '</pre></details>'
    : '';
  return '<div class="detail">' +
    '<h2>' + esc(f.finding_id) + ' ' +
      badge(f.cited ? 'cited by final' : 'not cited', f.cited ? 'ok' : '') + '</h2>' +
    '<div class="meta">' +
      badge((f.packs || []).join(', ') || 'unscoped') +
      '<span>' + esc(f.analyst || '—') + '</span>' +
      '<span>confidence ' + esc(f.confidence || '—') + '</span>' +
      '<span>' + esc(f.method || '—') + '</span>' +
      '<span>status ' + esc(f.status || '—') + '</span>' +
      '<span>model ' + esc(f.model || '—') + '</span>' +
      '<span>' + esc(when(f.created_at)) + '</span>' +
    '</div>' +
    '<p class="statement">' + esc(f.claim) + '</p>' +
    '<h4>Evidence</h4><div class="chips">' + evidenceHtml(f.evidence) + '</div>' +
    caveats + stats +
    '<h4>Cited by</h4>' +
    (citedBy.length
      ? '<div class="chips">' + citedBy.map((d) =>
          '<span class="chip static">' + esc(d.definition_id) + '</span>'
        ).join(' ') + '</div>'
      : '<p class="note">The assembled final definition does not cite this finding.</p>') +
    '<p class="note">Entry ' + esc(f.entry_id) + '</p>' +
    '</div>';
}

function renderFindings() {
  const run = currentRun();
  if (!run) return;
  const analysts = [...new Set(run.findings.map((f) => f.analyst))].sort();
  fillSelect('find-analyst', analysts, 'All analysts', state.findAnalyst);
  if (state.findAnalyst && !analysts.includes(state.findAnalyst)) {
    state.findAnalyst = '';
  }
  const items = run.findings.filter(findingMatches);
  $('find-count').textContent = items.length + ' of ' + run.findings.length + ' findings';
  const list = $('find-list');
  list.innerHTML = '';
  const selected = items.find((f) => f.finding_id === state.finding) || items[0] || null;
  state.finding = selected ? selected.finding_id : null;
  for (const finding of items) {
    const li = document.createElement('li');
    li.className = 'item' + (state.finding === finding.finding_id ? ' active' : '');
    li.innerHTML =
      '<div class="ref">' + esc(finding.finding_id) + ' ' +
        badge(finding.cited ? 'cited' : 'uncited', finding.cited ? 'ok' : '') + '</div>' +
      '<div class="claim">' + esc(clip(finding.claim, 150)) + '</div>' +
      '<div class="muted">' + esc(finding.analyst || '') + ' · ' +
        esc(finding.confidence || '') + ' · ' +
        esc((finding.packs || []).join(', ') || 'unscoped') + '</div>';
    li.onclick = () => { state.finding = finding.finding_id; renderFindings(); };
    list.appendChild(li);
  }
  $('find-detail').innerHTML = selected
    ? findingDetail(selected)
    : '<div class="empty">No findings match the filters.</div>';
}

function definitionCard(definition, run, final) {
  const findings = definition.supporting_findings || [];
  const occurrences = definition.supporting_occurrences || [];
  const consultations = definition.supporting_consultations || [];
  const packs = definition.packs || [];
  const title = esc(definition.definition_id || 'definition') + ' ' +
    (final ? badge('assembled result', 'ok')
      : badge(definition.is_final ? 'final record' : 'raw decision',
              definition.is_final ? 'ok' : ''));
  return '<section class="card definition">' +
    '<h3>' + title + '</h3>' +
    '<div class="meta">' +
      '<span>sense ' + esc(definition.sense_label || '—') + '</span>' +
      '<span>scope ' + esc(definition.scope || '—') + '</span>' +
      '<span>confidence ' + pct(definition.confidence) + '</span>' +
      '<span>source ' + esc(definition.source || '—') + '</span>' +
      (final ? '' : '<span>model ' + esc(definition.model || '—') + '</span>' +
        '<span>' + esc(when(definition.created_at)) + '</span>') +
      '<span>' + findings.length + ' findings · ' +
        occurrences.length + ' occurrences</span>' +
    '</div>' +
    '<p class="statement">' + esc(definition.statement || '') + '</p>' +
    '<div class="chips">' +
      (packs.length ? packs.map((p) => badge(p)).join(' ') : badge('no pack attribution')) +
    '</div>' +
    (findings.length
      ? '<details><summary>Supporting findings (' + findings.length +
        ')</summary><div class="chips">' + findings.map((id) =>
          '<button class="chip" data-id="' + esc(id) +
          '" onclick="openFinding(this.dataset.id)">' + esc(id) + '</button>'
        ).join(' ') + '</div></details>'
      : '') +
    (occurrences.length
      ? '<details><summary>Supporting occurrences (' + occurrences.length +
        ')</summary><div class="chips">' + occurrences.map((id) =>
          '<button class="chip" data-occ="' + esc(id) +
          '" onclick="openOccurrence(this.dataset.occ)">' + esc(id) + '</button>'
        ).join(' ') + '</div></details>'
      : '') +
    (consultations.length
      ? '<h4>Consultations cited</h4><div class="chips">' + consultations.map((id) =>
          '<button class="chip" data-consult="' + esc(id) +
          '" onclick="openConsultation(this.dataset.consult)">' + esc(id) + '</button>'
        ).join(' ') + '</div>'
      : '') +
    ((definition.alternatives_considered || []).length
      ? '<h4>Alternatives considered</h4><ul>' +
        definition.alternatives_considered.map((item) =>
          '<li>' + esc(item) + '</li>').join('') + '</ul>'
      : '') +
    (final ? '' : '<p class="note">Entry ' + esc(definition.entry_id) + '</p>') +
    '</section>';
}

function checkMatches(check) {
  if (!state.pack) return true;
  if (check.target_kind === 'definition') return true;
  return (check.target_packs || []).includes(state.pack);
}

function verificationCard(verification) {
  const checks = (verification.checks || []).filter(checkMatches);
  const rows = checks.map((check) => {
    const target = check.target_kind === 'finding'
      ? '<button class="chip" data-id="' + esc(check.target_id) +
        '" onclick="openFinding(this.dataset.id)">' + esc(check.target_id) + '</button>'
      : '<span class="chip static">' + esc(check.target_id) + '</span>';
    const citations = (check.citation_checks || []).length
      ? '<details><summary>' + check.citation_checks.length +
        ' citation checks</summary><ul>' + check.citation_checks.map((item) =>
          '<li>' + esc(item.ref) + ' · ' + (item.resolved ? 'resolved' : 'unresolved') +
          (item.note ? ' — ' + esc(item.note) : '') + '</li>').join('') + '</ul></details>'
      : '';
    const verdictClass = check.verdict === 'supported' ? 'ok'
      : check.verdict === 'refuted' ? 'bad' : 'warn';
    return '<tr><td>' + target + '</td><td>' +
      badge(check.verdict, verdictClass) + '</td><td>' +
      esc(check.reason || '') + citations + '</td></tr>';
  }).join('');
  const blocking = verification.blocking_issues || [];
  return '<section class="card">' +
    '<h3>Round ' + esc(verification.round) + ' ' +
      badge(blocking.length + ' blocking', blocking.length ? 'bad' : 'ok') + '</h3>' +
    '<div class="meta"><span>verifier ' +
      esc(verification.verifier_context_id || '—') + '</span>' +
      '<span>' + checks.length + ' checks shown</span></div>' +
    '<p>' + esc(verification.summary || '') + '</p>' +
    (blocking.length
      ? '<h4>Blocking issues</h4><ul>' + blocking.map((item) =>
          '<li>' + esc(item) + '</li>').join('') + '</ul>'
      : '') +
    (rows
      ? '<table class="checks"><thead><tr><th>Target</th><th>Verdict</th>' +
        '<th>Reason</th></tr></thead><tbody>' + rows + '</tbody></table>'
      : '<p class="note">No checks match the pack filter.</p>') +
    '</section>';
}

function panelSection(panel) {
  if (!panel) return '';
  const transcript = (panel.transcript || []).map((message, index) =>
    '<div class="message"><div class="speaker">' +
    esc(message.speaker || ('turn ' + (index + 1))) + '</div>' +
    '<div class="content">' + esc(message.content || '') + '</div></div>'
  ).join('');
  const concerns = (panel.concerns || []).length
    ? '<h4>Concerns</h4><ul>' + panel.concerns.map((item) =>
        '<li>' + esc(item) + '</li>').join('') + '</ul>'
    : '';
  const dissent = (panel.dissent || []).length
    ? '<h4>Dissent</h4><ul>' + panel.dissent.map((item) =>
        '<li>' + esc(item) + '</li>').join('') + '</ul>'
    : '';
  return '<h3 class="section-title">Final panel</h3>' +
    '<section class="card">' +
      '<h3>' + esc(panel.panel_id) + ' ' +
        badge(panel.verdict, panel.verdict === 'accept' ? 'ok' :
          panel.verdict === 'reject' ? 'bad' : 'warn') + '</h3>' +
      '<div class="meta">' +
        badge('confidence ' + (panel.confidence || '—'),
          confidenceClass(panel.confidence)) +
        '<span>' + esc((panel.participants || []).join(', ')) + '</span>' +
        '<span>' + esc((panel.model_profiles || []).join(', ')) + '</span>' +
      '</div>' +
      '<p class="statement">' + esc(panel.summary || '') + '</p>' +
      concerns + dissent +
      '<h4>Discussion</h4>' + (transcript || '<p class="note">No transcript.</p>') +
    '</section>';
}

function thesisSection(record) {
  if (!record || !record.thesis) return '';
  const thesis = record.thesis;
  return '<h3 class="section-title">Thesis</h3>' +
    '<section class="card">' +
      '<h3>' + esc(thesis.title) + '</h3>' +
      '<p class="statement">' + esc(thesis.abstract) + '</p>' +
      '<div class="meta">' +
        '<span>' + (thesis.claims || []).length + ' claims</span>' +
        '<span>' + (thesis.sections || []).length + ' sections</span>' +
        '<span>model ' + esc(record.model_profile || '—') + '</span>' +
      '</div>' +
      ((thesis.dissent || []).length
        ? '<h4>Dissent</h4><ul>' + thesis.dissent.map((item) =>
            '<li>' + esc(item) + '</li>').join('') + '</ul>'
        : '') +
    '</section>';
}

function renderSynthesis() {
  const run = currentRun();
  if (!run) return;
  const definitions = (run.definitions || []).filter((definition) =>
    !state.pack || (definition.packs || []).includes(state.pack)
  );
  const unresolved = run.unresolved || [];
  let html = '<h2>Synthesis and verification</h2>' +
    '<div class="meta">' +
      '<span>' + esc(run.driver || 'not assembled') + '</span>' +
      '<span>' + run.definitions.length + ' definition decisions</span>' +
      '<span>' + run.verifications.length + ' verification rounds</span>' +
      (run.usage
        ? '<span>' + run.usage.calls + ' calls · ' +
          Number(run.usage.input_tokens).toLocaleString() + ' in / ' +
          Number(run.usage.output_tokens).toLocaleString() + ' out · $' +
          Number(run.usage.estimated_cost_usd || 0).toFixed(4) + '</span>'
        : '') +
    '</div>' +
    (state.pack
      ? '<p class="note">Pack filter: definition decisions that cite findings from ' +
        esc(state.pack) + '.</p>'
      : '');
  html += run.final_definition
    ? definitionCard(run.final_definition, run, true)
    : '<section class="card"><h3>Final definition</h3>' +
      '<p class="note">No assembled result. Run <code>ss assemble</code> after the driver completes.</p></section>';
  html += '<h3 class="section-title">Raw definition decisions (' +
    definitions.length + ')</h3>';
  html += definitions.length
    ? definitions.map((definition) => definitionCard(definition, run, false)).join('')
    : '<div class="empty">No definition decisions match this pack.</div>';
  html += '<h3 class="section-title">Verification rounds (' +
    run.verifications.length + ')</h3>';
  html += run.verifications.length
    ? run.verifications.map((verification) => verificationCard(verification)).join('')
    : '<div class="empty">No verification rounds.</div>';
  html += panelSection(run.panel);
  html += thesisSection(run.thesis);
  if (unresolved.length) {
    html += '<h3 class="section-title">Unresolved disputes (' + unresolved.length +
      ')</h3><section class="card"><ul>' + unresolved.map((item) =>
        '<li>' + esc(item) + '</li>').join('') + '</ul></section>';
  }
  $('synth-body').innerHTML = html;
}

function hayQuestion(question) {
  return [question.question_id, question.why, question.complexity,
    question.confidence, question.status, question.pack, question.author,
    question.model, question.answer, question.error,
    (question.evidence || []).map((item) =>
      (item.ref || '') + ' ' + (item.quote || '')).join(' ')
  ].join(' ').toLowerCase();
}

function questionDetail(question, run) {
  const consultation =
    (run.consultations || []).find((item) =>
      item.entry_id === question.consultation_entry_id) ||
    (run.consultations || []).find((item) =>
      item.question_entry_id === question.entry_id);
  let answer;
  if (consultation) {
    const participants = (consultation.participants || []).map((name, index) =>
      badge(name + ' · ' + ((consultation.model_profiles || [])[index] || '?'))
    ).join(' ');
    const dissent = (consultation.dissent || []).length
      ? '<h4>Dissent</h4><ul>' + consultation.dissent.map((item) =>
          '<li>' + esc(item) + '</li>').join('') + '</ul>'
      : '';
    const transcript = (consultation.transcript || []).length
      ? consultation.transcript.map((message, index) =>
          '<div class="message"><div class="speaker">' +
          esc(message.speaker || ('turn ' + (index + 1))) + '</div>' +
          '<div class="content">' + esc(message.content || '') + '</div></div>'
        ).join('')
      : '<p class="note">No transcript was recorded.</p>';
    answer = '<p class="statement">' +
      esc(consultation.conclusion || 'No conclusion recorded.') + '</p>' +
      '<div class="meta">' +
        badge('confidence ' + (consultation.confidence || '—'),
          confidenceClass(consultation.confidence)) +
        badge('panel ' + (consultation.panel_runner || 'unknown'),
          consultation.panel_runner === 'fake' ? 'warn' :
            consultation.panel_runner === 'ag2' ? 'ok' : '') +
        '<span>' + esc(consultation.consultation_id) + '</span>' +
        '<span>' + esc(when(consultation.created_at)) + '</span>' +
      '</div>' +
      '<h4>Participants</h4><div class="chips">' + participants + '</div>' +
      dissent +
      '<h4>Discussion</h4>' + transcript;
  } else {
    answer = '<p class="note">No consultation recorded for this question.</p>';
    if (question.status === 'open') {
      answer += '<p class="note">Baseline runs use <code>--consult off</code>. ' +
        'Start the panel with <code>ss consult serve --run ...</code> to answer it.</p>';
    }
    if (question.status === 'abandoned') {
      answer += '<p class="note">The panel abandoned this question.</p>';
    }
  }
  if (question.error) {
    answer += '<section class="card"><h3>Consultation error</h3><p>' +
      esc(question.error) + '</p></section>';
  }
  return '<div class="detail">' +
    '<h2>' + esc(question.question_id) + ' ' +
      badge(question.status, statusClass(question.status)) + '</h2>' +
    '<div class="meta">' +
      badge(question.pack || 'unscoped') +
      '<span>complexity ' + esc(question.complexity || '—') + '</span>' +
      '<span>analyst confidence ' + esc(question.confidence || '—') + '</span>' +
      (question.disagreement ? badge('disagreement', 'bad') : '') +
      '<span>' + esc(question.author || '—') + '</span>' +
      '<span>model ' + esc(question.model || '—') + '</span>' +
      '<span>' + esc(when(question.created_at)) + '</span>' +
    '</div>' +
    '<p class="statement">' +
      (question.why ? esc(question.why) : '<span class="note">No question text recorded.</span>') +
    '</p>' +
    '<h4>Evidence</h4><div class="chips">' + evidenceHtml(question.evidence) + '</div>' +
    '<h3 class="section-title">Panel answer</h3>' + answer +
    '<p class="note">Entry ' + esc(question.entry_id) + '</p>' +
    '</div>';
}

function renderConsultations() {
  const run = currentRun();
  if (!run) return;
  const items = run.questions.filter((question) =>
    (!state.pack || question.pack === state.pack) &&
    (!state.consultStatus || question.status === state.consultStatus) &&
    (!state.consultComplexity || question.complexity === state.consultComplexity) &&
    (!state.rq || hayQuestion(question).includes(state.rq.toLowerCase()))
  );
  $('consult-count').textContent =
    items.length + ' of ' + run.questions.length + ' questions';
  const list = $('consult-list');
  list.innerHTML = '';
  const selected = items.find((question) => question.entry_id === state.question) ||
    items[0] || null;
  state.question = selected ? selected.entry_id : null;
  for (const question of items) {
    const li = document.createElement('li');
    li.className = 'item' + (state.question === question.entry_id ? ' active' : '');
    li.innerHTML =
      '<div class="ref">' + esc(question.question_id) + ' ' +
        badge(question.pack || 'unscoped') + ' ' +
        badge(question.status, statusClass(question.status)) + '</div>' +
      '<div class="claim">' + esc(clip(question.why || 'No question text', 150)) + '</div>' +
      '<div class="muted">' + esc(question.complexity || '') + ' complexity · ' +
        (question.consultation_id ? 'answered' : 'not consulted') + '</div>';
    li.onclick = () => { state.question = question.entry_id; renderConsultations(); };
    list.appendChild(li);
  }
  $('consult-detail').innerHTML = selected
    ? questionDetail(selected, run)
    : '<div class="empty">No questions match the filters.</div>';
}

function openOccurrence(ref) {
  const occurrence = D.occurrences.find((item) => item.k === ref);
  if (!occurrence) {
    toast('Occurrence not in the corpus payload: ' + ref);
    return;
  }
  setView('corpus', true);
  state.selected = occurrence.k;
  state.q = '';
  state.corpus = '';
  state.book = '';
  state.method = '';
  state.sense = '';
  $('search').value = '';
  $('corpus').value = '';
  $('book').value = '';
  $('method').value = '';
  $('sense').value = '';
  renderList();
  renderDetail(occurrence);
  const main = document.querySelector('#view-corpus main');
  if (main) main.scrollTop = 0;
}

function openFinding(id) {
  const run = currentRun();
  if (!run || !run.findings.some((finding) => finding.finding_id === id)) {
    toast('Finding not in this run: ' + id);
    return;
  }
  state.pack = '';
  state.rq = '';
  state.findAnalyst = '';
  state.findConfidence = '';
  state.findCited = '';
  $('run-search').value = '';
  $('find-analyst').value = '';
  $('find-confidence').value = '';
  $('find-cited').value = '';
  fillPackOptions();
  setView('findings', true);
  state.finding = id;
  renderFindings();
}

function openConsultation(id) {
  const run = currentRun();
  if (!run) return;
  const consultation = (run.consultations || []).find((item) =>
    item.consultation_id === id || item.entry_id === id
  );
  if (!consultation) {
    toast('Consultation not found: ' + id);
    return;
  }
  const question =
    (run.questions || []).find((item) =>
      item.entry_id === consultation.question_entry_id) ||
    (run.questions || []).find((item) =>
      item.question_id === consultation.question_id);
  state.pack = '';
  state.rq = '';
  state.consultStatus = '';
  state.consultComplexity = '';
  $('run-search').value = '';
  $('consult-status').value = '';
  $('consult-complexity').value = '';
  fillPackOptions();
  setView('consult', true);
  state.question = question ? question.entry_id : null;
  renderConsultations();
}

$('run-select').onchange = (event) => {
  state.run = Number(event.target.value);
  state.pack = '';
  state.rq = '';
  state.finding = null;
  state.question = null;
  $('run-search').value = '';
  fillPackOptions();
  updateTabs();
  renderRunView();
};
$('pack-select').onchange = (event) => {
  state.pack = event.target.value;
  renderRunView();
};
$('run-search').oninput = (event) => {
  state.rq = event.target.value;
  renderRunView();
};
$('find-confidence').onchange = (event) => {
  state.findConfidence = event.target.value;
  renderFindings();
};
$('find-analyst').onchange = (event) => {
  state.findAnalyst = event.target.value;
  renderFindings();
};
$('find-cited').onchange = (event) => {
  state.findCited = event.target.value;
  renderFindings();
};
$('consult-status').onchange = (event) => {
  state.consultStatus = event.target.value;
  renderConsultations();
};
$('consult-complexity').onchange = (event) => {
  state.consultComplexity = event.target.value;
  renderConsultations();
};

document.querySelectorAll('#tabs button').forEach((button) => {
  button.onclick = () => {
    if (button.disabled) return;
    setView(button.dataset.view);
  };
});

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

if (RUNS.length) {
  fillRunOptions();
  fillPackOptions();
  updateTabs();
  setView(state.view);
}
</script>
</body>
</html>
"""
