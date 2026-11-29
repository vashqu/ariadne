// ARIADNE's page (DESIGN §7). Plain JS, no framework. Two backends with the same JSON:
// - the local app: the description is only sent in POST bodies to the local server (127.0.0.1);
// - the static site (<html data-backend="browser">, built by pages/build.py): web/engine/ answers in the browser and
//   nothing leaves the device; the only requests are for the site's own data files.
// Privacy (DESIGN §8): the description is never put in the URL (only #trial=<id> is) and never stored in the browser;
// localStorage only keeps language, mode and the AI toggle.
const BROWSER = document.documentElement.dataset.backend === 'browser';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

// h('p', {class: 'x', onclick: fn}, 'text', child): every string becomes a text node, never HTML.
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked') el.checked = !!v;
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false || kid === '') continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const prefs = {
  get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode: preferences just aren't kept */ } },
};

const state = {
  lang: prefs.get('lang', 'el') === 'en' ? 'en' : 'el',
  mode: prefs.get('mode', 'patient') === 'clinician' ? 'clinician' : 'patient',
  llmOn: prefs.get('llm', 'on') !== 'off',
  strings: {}, status: undefined, // undefined: not loaded yet; null: server unreachable
  parsed: null, form: null, results: null, resultById: {},
  trials: {}, detailId: null, detailEnglish: false, summaries: {},
  pull: null,
};

// --- server --------------------------------------------------------------------------------------

let engine = null;

async function browserApi(path, body) {
  engine ||= import('./engine/engine.js').then((m) => m.createBrowserEngine('data/'));
  engine.catch(() => { engine = null; }); // retry on the next call (e.g. after a network error)
  const e = await engine;
  if (path === '/api/status') return e.status();
  if (path === '/api/parse') return e.parse(body);
  if (path === '/api/search') return e.search(body);
  const m = path.match(/^\/api\/trial\/(.+)$/);
  if (m) return e.trial(decodeURIComponent(m[1]));
  throw Object.assign(new Error('not available'), { status: 404 });
}

async function api(path, { body, method } = {}) {
  if (BROWSER) return browserApi(path, body);
  const opts = { method: method || (body !== undefined ? 'POST' : 'GET'), headers: {} };
  if (opts.method !== 'GET') {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body ?? {});
  }
  const r = await fetch(path, opts);
  if (!r.ok) {
    let detail = null;
    try { detail = (await r.json()).detail; } catch { /* not JSON */ }
    const err = new Error(`HTTP ${r.status}`);
    err.status = r.status; err.detail = detail;
    throw err;
  }
  return r.json();
}

async function refreshStatus() {
  try {
    state.status = await api('/api/status');
  } catch {
    state.status = null;
  }
  renderAll();
}

// --- text ----------------------------------------------------------------------------------------

function t(key, vars) {
  let s = state.strings[key];
  if (s === undefined) s = key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

async function setLang(lang) {
  state.lang = lang;
  prefs.set('lang', lang);
  try { state.strings = await (await fetch(`locales/${lang}.json`)).json(); } catch { state.strings = {}; }
  document.documentElement.lang = lang;
  document.title = `ΑΡΙΑΔΝΗ · ${t('app.title')}`;
  renderAll();
}

function applyStatic() {
  for (const el of $$('[data-i18n]')) el.textContent = t((BROWSER && el.dataset.i18nBrowser) || el.dataset.i18n);
  for (const el of $$('[data-i18n-placeholder]')) el.placeholder = t(el.dataset.i18nPlaceholder);
  for (const el of $$('[data-i18n-aria]')) el.setAttribute('aria-label', t(el.dataset.i18nAria));
  for (const b of $$('[data-lang]')) b.setAttribute('aria-pressed', b.dataset.lang === state.lang);
  for (const b of $$('[data-mode]')) b.setAttribute('aria-pressed', b.dataset.mode === state.mode);
  document.body.classList.toggle('clinician', state.mode === 'clinician');
}

const num = (x) => (x === null || x === undefined ? '' : String(+x));
const regionName = (id) => state.status?.regions?.[id]?.[state.lang] || id;
const isGreekUI = () => state.lang === 'el';

function phaseLabel(phases, studyType) {
  if (studyType === 'OBSERVATIONAL') return t('phase.observational');
  if (!phases?.length || phases.includes('na')) return t('phase.na');
  return phases.map((p) => t(`phase.p_${p}`)).join(' / ');
}

function phaseExplain(phases, studyType) {
  if (studyType === 'OBSERVATIONAL') return t('phase.explain_observational');
  const order = ['early_1', '1', '2', '3', '4'];
  const top = (phases || []).filter((p) => order.includes(p)).sort((a, b) => order.indexOf(b) - order.indexOf(a))[0];
  return top ? t(`phase.explain_${top}`) : '';
}

function ageRange(lo, hi) {
  if (lo != null && hi != null) return t('age.range', { lo: num(lo), hi: num(hi) });
  if (lo != null) return t('age.min', { lo: num(lo) });
  if (hi != null) return t('age.max', { hi: num(hi) });
  return t('age.any');
}

const safeUrl = (u) => (typeof u === 'string' && /^https:\/\//.test(u) ? u : null);
const extLink = (href, text) => (safeUrl(href) ? h('a', { href, target: '_blank', rel: 'noreferrer noopener' }, text) : null);

function highlight(text, terms) {
  const words = [...new Set((terms || []).filter((w) => w && w.length > 1))].sort((a, b) => b.length - a.length);
  if (!words.length) return [text];
  const esc = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const re = new RegExp(`(?<![\\p{L}\\p{N}])(${esc.join('|')})(?![\\p{L}\\p{N}])`, 'giu');
  const out = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    out.push(text.slice(last, m.index), h('mark', {}, m[0]));
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}

// --- header: AI toggle, freshness -----------------------------------------------------------------

const llmAvailable = () => !!(state.status?.llm?.running && state.status?.llm?.installed);
const llmActive = () => state.llmOn && llmAvailable();

function renderLlmButton() {
  const b = $('#llm-button');
  const on = llmActive();
  if (state.status === undefined) { b.textContent = t(state.llmOn ? 'llm.button_on' : 'llm.button_off'); return; }
  b.textContent = on ? t('llm.button_on') : state.llmOn && state.status ? t('llm.button_unavailable') : t('llm.button_off');
  b.classList.toggle('on', on);
  b.classList.toggle('warn', state.llmOn && !!state.status && !on);
}

function renderFreshness() {
  const p = $('#freshness');
  const s = state.status;
  if (s === undefined) { p.textContent = ''; return; }
  if (!s) { p.textContent = t(BROWSER ? 'error.data' : 'error.server'); p.className = 'warn'; return; }
  const dates = s.data_fetched_at || {};
  p.className = s.data_stale ? 'warn' : '';
  p.replaceChildren(
    t('data.updated', { date: s.data_last_updated || '?' }), ' ',
    h('span', { class: 'muted' }, t('data.per_source', {
      ctgov: (dates.ctgov || '?').slice(0, 10), ctis: (dates.ctis || '?').slice(0, 10) })),
    s.data_stale ? h('strong', {}, ' ', t('data.stale')) : null,
  );
}

function renderLlmDialog() {
  const d = $('#llm-dialog');
  if (!d.open) return;
  const s = state.status?.llm || {};
  const pull = state.pull;
  let statusPart;
  if (pull && !pull.error) {
    statusPart = [h('p', {}, t('llm.downloading', { pct: pull.pct })),
      h('progress', { max: 100, value: pull.pct, 'aria-label': t('llm.downloading', { pct: pull.pct }) })];
  } else if (!state.status) {
    statusPart = h('p', { class: 'warn' }, t('error.server'));
  } else if (!s.running) {
    statusPart = [h('p', {}, t('llm.ollama_missing')),
      h('p', {}, extLink('https://ollama.com/download', t('llm.ollama_link'))),
      h('button', { type: 'button', onclick: refreshStatus }, t('llm.check_again'))];
  } else if (!s.installed) {
    statusPart = [h('p', {}, t('llm.not_installed', { gb: s.download_gb })),
      h('button', { type: 'button', class: 'primary', onclick: startPull }, t('llm.download', { gb: s.download_gb }))];
  } else {
    statusPart = [h('p', {}, t('llm.installed', { model: s.model })),
      h('button', { type: 'button', class: 'danger', onclick: removeModel }, t('llm.remove'))];
  }
  d.replaceChildren(h('div', { class: 'dialog-inner' },
    h('h2', { id: 'llm-title' }, t('llm.title')),
    h('p', {}, t('llm.intro')),
    h('ul', { class: 'compare' },
      h('li', {}, h('strong', {}, t('llm.with_ai_title')), ' ', t('llm.with_ai', { gb: s.download_gb ?? 4 })),
      h('li', {}, h('strong', {}, t('llm.without_ai_title')), ' ', t('llm.without_ai', { gb: s.opus_mt_gb ?? 0.6 }))),
    h('label', { class: 'switch' },
      h('input', { type: 'checkbox', checked: state.llmOn, onchange: (e) => {
        state.llmOn = e.target.checked; prefs.set('llm', state.llmOn ? 'on' : 'off'); renderAll(); } }),
      ' ', t('llm.use_ai')),
    h('div', { class: 'llm-status' }, statusPart),
    pull?.error ? h('p', { class: 'warn' }, t('llm.download_failed')) : null,
    h('p', { class: 'muted' }, t('llm.no_text_sent')),
    h('div', { class: 'actions' }, h('button', { type: 'button', onclick: () => d.close() }, t('common.close'))),
  ));
}

async function openLlmDialog() {
  const d = $('#llm-dialog');
  d.showModal();
  renderLlmDialog();
  await refreshStatus();
}

async function startPull() {
  const gb = state.status?.llm?.download_gb ?? 4;
  if (!confirm(t('llm.download_confirm', { gb }))) return;
  state.pull = { pct: 0, parts: {}, done: false, error: null };
  renderLlmDialog();
  try {
    const r = await fetch('/api/model/pull', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    let shown = -1;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, i);
        buf = buf.slice(i + 1);
        if (!line.trim()) continue;
        const e = JSON.parse(line);
        if (e.error) state.pull.error = e.error;
        if (e.digest && e.total) state.pull.parts[e.digest] = { total: e.total, completed: e.completed || 0 };
        if (e.status === 'success') state.pull.done = true;
        const parts = Object.values(state.pull.parts);
        const total = parts.reduce((a, p) => a + p.total, 0);
        state.pull.pct = total ? Math.floor((100 * parts.reduce((a, p) => a + p.completed, 0)) / total) : 0;
        if (state.pull.pct !== shown || e.error || e.status === 'success') { shown = state.pull.pct; renderLlmDialog(); }
      }
    }
  } catch (err) {
    state.pull.error = String(err);
  }
  if (state.pull.done && !state.pull.error) state.pull = null;
  else state.pull.error = state.pull.error || 'incomplete';
  await refreshStatus();
  renderLlmDialog();
}

async function removeModel() {
  if (!confirm(t('llm.remove_confirm'))) return;
  try { await api('/api/model', { method: 'DELETE' }); } catch { alert(t('llm.remove_failed')); }
  await refreshStatus();
  renderLlmDialog();
}

// --- step 1: describe -----------------------------------------------------------------------------

function setStatus(sel, text, cls = '') {
  const el = $(sel);
  el.textContent = text;
  el.className = `status ${cls}`;
}

async function analyse() {
  const text = $('#description').value.trim();
  if (!text) { setStatus('#analyse-status', t('describe.empty'), 'warn'); return; }
  const useLlm = llmActive();
  const btn = $('#analyse');
  btn.disabled = true;
  setStatus('#analyse-status', useLlm ? t('describe.analysing_llm')
    : state.status?.opus_mt_cached === false ? t('describe.analysing_download', { gb: state.status.llm?.opus_mt_gb ?? 0.6 })
      : t('describe.analysing'), 'busy');
  try {
    const r = await api('/api/parse', { body: { text, use_llm: useLlm } });
    state.parsed = r;
    state.form = formFrom(r, useLlm);
    state.results = null;
    renderReview();
    renderResults();
    setStatus('#analyse-status', '');
    $('#step-review').scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (!useLlm) refreshStatus(); // Opus-MT may just have been downloaded
  } catch {
    setStatus('#analyse-status', t('error.parse'), 'warn');
  } finally {
    btn.disabled = false;
  }
}

function formFrom(r, askedLlm) {
  const p = r.profile;
  return {
    text_en: p.text_en, age: p.age, sex: p.sex || '', region: p.region || '',
    conditions: [...p.conditions], negated: [...p.negated], biomarkers: [...p.biomarkers],
    prior_treatments: [...p.prior_treatments], stage: p.stage || '', ecog: p.ecog, prior_lines: p.prior_lines,
    phases: [], include_closed: false,
    sources: r.sources, language: r.language, glossary: r.glossary, mode: r.mode, fallback: r.fallback,
    aiSkipped: state.llmOn && !askedLlm && !BROWSER,
  };
}

// --- step 2: review -------------------------------------------------------------------------------

function sourceBadge(field) {
  const src = state.form?.sources?.[field];
  const key = { regex: 'source.text', dictionary: 'source.text', llm: 'source.ai', rule: 'source.rule', 'opus-mt': 'source.mt',
    glossary: 'source.glossary' }[src];
  return key ? h('span', { class: `badge src-${src}` }, t(key)) : null;
}

function chipField(key, labelKey, hintKey) {
  const f = state.form;
  const label = t(labelKey);
  const list = h('ul', { class: 'chips' });
  const input = h('input', { type: 'text', autocomplete: 'off', placeholder: t('chips.add'),
    'aria-label': t('chips.add_to', { field: label }) });
  const draw = () => list.replaceChildren(...f[key].map((v, i) => h('li', { class: 'chip' }, v,
    h('button', { type: 'button', class: 'chip-x', 'aria-label': t('chips.remove', { item: v }),
      onclick: () => { f[key].splice(i, 1); draw(); input.focus(); } }, '×'))));
  const add = () => {
    const v = input.value.trim().replace(/[,;]$/, '').trim();
    if (v && !f[key].some((x) => x.toLowerCase() === v.toLowerCase())) { f[key].push(v); draw(); }
    input.value = '';
  };
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ',' || e.key === ';') { e.preventDefault(); add(); } });
  input.addEventListener('blur', add);
  draw();
  return h('div', { class: 'field' }, h('div', { class: 'label' }, label, ' ', sourceBadge(key)), list, input,
    hintKey ? h('p', { class: 'hint' }, t(hintKey)) : null);
}

function renderReview() {
  const sec = $('#step-review');
  const f = state.form;
  if (!f) { sec.hidden = true; return; }
  sec.hidden = false;
  const clinician = state.mode === 'clinician';
  const regions = Object.keys(state.status?.regions || {});
  const notes = [];
  if (f.aiSkipped) notes.push(t('review.ai_off_unavailable'));
  if (f.fallback) notes.push(t(`review.fallback_${f.fallback}`));
  if (f.mode === 'no-llm') notes.push(t('review.no_llm_fields'));
  if (f.mode === 'no-model') notes.push(t('review.no_model_fields'));
  const noModel = f.mode === 'no-model';

  const numInput = (key, attrs) => h('input', { type: 'number', inputmode: 'numeric', value: num(f[key]), ...attrs,
    oninput: (e) => { f[key] = e.target.value === '' || !e.target.validity.valid ? null : Number(e.target.value); } });

  sec.replaceChildren(
    h('h2', { id: 'review-title' }, h('span', { class: 'step' }, '2'), ' ', t('review.title')),
    h('p', { class: 'hint' }, t(noModel ? 'review.hint_browser' : 'review.hint')),
    notes.map((n) => h('p', { class: 'note' }, n)),
    h('div', { class: 'field' },
      h('label', { for: 'text-en', class: 'label' }, t(f.language === 'el' && !noModel ? 'review.translation' : 'review.text'), ' ',
        sourceBadge('text_en')),
      h('textarea', { id: 'text-en', rows: 4, autocomplete: 'off', spellcheck: 'false', value: f.text_en,
        oninput: (e) => { f.text_en = e.target.value; } }),
      f.language === 'el' ? h('p', { class: 'hint' }, t(noModel ? 'review.search_text_hint' : 'review.translation_hint')) : null),
    f.glossary?.length ? h('details', { class: 'glossary' }, h('summary', {},
      t(noModel ? 'review.glossary_terms' : 'review.glossary', { n: f.glossary.length })),
      h('ul', {}, f.glossary.map((g) => h('li', {}, g)))) : null,
    h('div', { class: 'row' },
      h('div', { class: 'field small' }, h('label', { for: 'age', class: 'label' }, t('review.age'), ' ', sourceBadge('age')),
        numInput('age', { id: 'age', min: 0, max: 120, step: 'any' })),
      h('div', { class: 'field small' }, h('label', { for: 'sex', class: 'label' }, t('review.sex'), ' ', sourceBadge('sex')),
        h('select', { id: 'sex', onchange: (e) => { f.sex = e.target.value; } },
          ['', 'female', 'male'].map((v) => h('option', { value: v, selected: f.sex === v }, t(`sex.${v || 'unknown'}`))))),
      h('div', { class: 'field' }, h('label', { for: 'region', class: 'label' }, t('review.region'), ' ', sourceBadge('region')),
        h('select', { id: 'region', onchange: (e) => { f.region = e.target.value; } },
          h('option', { value: '', selected: !f.region }, t('review.region_all')),
          regions.map((r) => h('option', { value: r, selected: f.region === r }, regionName(r)))))),
    chipField('conditions', 'review.conditions'),
    chipField('negated', 'review.negated', 'review.negated_hint'),
    clinician ? [
      chipField('biomarkers', 'review.biomarkers'),
      chipField('prior_treatments', 'review.prior_treatments'),
      h('div', { class: 'row' },
        h('div', { class: 'field' }, h('label', { for: 'stage', class: 'label' }, t('review.stage'), ' ', sourceBadge('stage')),
          h('input', { id: 'stage', type: 'text', autocomplete: 'off', value: f.stage, oninput: (e) => { f.stage = e.target.value; } })),
        h('div', { class: 'field small' }, h('label', { for: 'ecog', class: 'label' }, 'ECOG', ' ', sourceBadge('ecog')),
          h('select', { id: 'ecog', onchange: (e) => { f.ecog = e.target.value === '' ? null : Number(e.target.value); } },
            ['', 0, 1, 2, 3, 4, 5].map((v) => h('option', { value: v, selected: num(f.ecog) === String(v) }, v === '' ? '—' : v)))),
        h('div', { class: 'field small' }, h('label', { for: 'lines', class: 'label' }, t('review.prior_lines'), ' ', sourceBadge('prior_lines')),
          numInput('prior_lines', { id: 'lines', min: 0, max: 30, step: 1 }))),
      h('p', { class: 'hint' }, t('review.not_filters')),
    ] : (f.biomarkers.length || f.prior_treatments.length)
      ? h('p', { class: 'hint' }, t('review.also_used', { items: [...f.biomarkers, ...f.prior_treatments].join(', ') }))
      : null,
    h('details', { class: 'more' }, h('summary', {}, t('review.more_filters')),
      h('fieldset', {}, h('legend', {}, t('review.phase')),
        (state.status?.phases || []).map((p) => h('label', { class: 'check' },
          h('input', { type: 'checkbox', checked: f.phases.includes(p), onchange: (e) => {
            f.phases = e.target.checked ? [...f.phases, p] : f.phases.filter((x) => x !== p); } }),
          ' ', t(`phase.p_${p}`)))),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: f.include_closed,
        onchange: (e) => { f.include_closed = e.target.checked; } }), ' ', t('review.include_closed'))),
    h('div', { class: 'actions' },
      h('button', { type: 'button', id: 'search', class: 'primary', onclick: runSearch }, t('review.search')),
      h('span', { id: 'search-status', class: 'status', role: 'status', 'aria-live': 'polite' })),
  );
}

async function runSearch() {
  const f = state.form;
  const body = {
    text_en: f.text_en, conditions: f.conditions, biomarkers: f.biomarkers, prior_treatments: f.prior_treatments,
    negated: f.negated, age: f.age ?? null, sex: f.sex || null, regions: f.region ? [f.region] : null,
    phases: f.phases.length ? f.phases : null, include_closed: f.include_closed, n: 20,
  };
  const btn = $('#search');
  btn.disabled = true;
  setStatus('#search-status', t('review.searching'), 'busy');
  try {
    state.results = await api('/api/search', { body });
    state.resultById = Object.fromEntries(state.results.results.map((c) => [c.trial_id, c]));
    setStatus('#search-status', '');
    renderResults();
    $('#results').scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) {
    setStatus('#search-status', e.status === 400 ? t('error.empty_search') : t('error.search'), 'warn');
  } finally {
    btn.disabled = false;
  }
}

// --- results --------------------------------------------------------------------------------------

function pick(obj, base) {
  // Greek UI: official Greek registry text when there is some (CTIS), else English.
  const el = isGreekUI() && obj[`${base}_el`] && obj[`${base}_el`].length ? obj[`${base}_el`] : null;
  return { value: el || obj[`${base}_en`], greek: !!el };
}

function flagChips(flags) {
  return flags?.length ? h('ul', { class: 'flags' }, flags.map((fl) => h('li', {}, t(`flag.${fl}`)))) : null;
}

function noticeList(notices) {
  if (!notices?.length) return null;
  return h('ul', { class: 'notices' }, notices.map((n) => h('li', {},
    t(n.kind === 'exclusion_mention' ? 'notice.exclusion_mention' : 'notice.inclusion_negated', { term: n.term }),
    h('q', {}, n.criterion.length > 220 ? `${n.criterion.slice(0, 220)} …` : n.criterion))));
}

function resultCard(c) {
  const title = pick(c, 'title');
  const summary = pick(c, 'summary');
  const clinician = state.mode === 'clinician';
  const region = state.form?.region;
  const why = [];
  if (c.matched_terms.length) why.push(t('why.matches', { terms: c.matched_terms.join(', ') }));
  if (region && c.regions.includes(region)) why.push(t('why.region', { region: regionName(region) }));
  return h('li', { class: 'card' },
    h('h3', {}, h('a', { href: `#trial=${encodeURIComponent(c.trial_id)}` }, title.value || c.trial_id)),
    isGreekUI() && !title.greek ? h('span', { class: 'badge en-only' }, t('trial.english_only')) : null,
    h('p', { class: 'meta' },
      h('span', { class: `badge status-${c.status_tag}` }, t(`status.${c.status_tag}`)), ' ',
      phaseLabel(c.phase, c.study_type), ' · ', ageRange(c.min_age_years, c.max_age_years), ' · ',
      t(`trial_sex.${c.sex}`), ' · ', c.regions.map(regionName).join(', ') || t('trial.region_unknown')),
    !clinician && phaseExplain(c.phase, c.study_type) ? h('p', { class: 'hint' }, phaseExplain(c.phase, c.study_type)) : null,
    summary.value ? h('p', { class: 'summary' }, summary.value) : null,
    why.length ? h('p', { class: 'why' }, why.join(' · ')) : null,
    clinician ? h('p', { class: 'why muted' }, t('why.ranks', {
      bm25: c.bm25_rank ?? '—', dense: c.dense_rank ?? '—', field: c.best_chunk || '—', score: c.score })) : null,
    flagChips(c.flags),
    noticeList(c.notices),
  );
}

function renderResults() {
  const sec = $('#results');
  const r = state.results;
  if (!r) { sec.hidden = true; sec.replaceChildren(); return; }
  sec.hidden = false;
  sec.replaceChildren(
    h('h2', {}, h('span', { class: 'step' }, '3'), ' ', t('results.title')),
    h('p', { class: 'hint' }, r.results.length ? t('results.count', { n: r.results.length, total: r.total_candidates })
      : t('results.none')),
    h('p', { class: 'note' }, t('results.not_verdict')),
    state.mode === 'clinician' ? h('details', { class: 'queries' }, h('summary', {}, t('results.queries')),
      h('ol', {}, r.queries.map((q) => h('li', {}, q)))) : null,
    h('ol', { class: 'cards' }, r.results.map(resultCard)),
  );
}

// --- trial detail (#trial=<id>) ---------------------------------------------------------------------

function route() {
  const m = location.hash.match(/^#trial=([A-Za-z0-9._-]+)$/);
  if (m) openDetail(decodeURIComponent(m[1]));
  else closeDetailView();
}

async function openDetail(id) {
  const box = $('#detail');
  box.hidden = false;
  document.body.classList.add('modal-open');
  if (state.detailId !== id) state.detailEnglish = false;
  state.detailId = id;
  if (!state.trials[id]) {
    box.replaceChildren(h('div', { class: 'detail-inner' }, h('p', {}, t('detail.loading'))));
    try {
      state.trials[id] = await api(`/api/trial/${encodeURIComponent(id)}`);
    } catch {
      box.replaceChildren(h('div', { class: 'detail-inner' }, h('p', { class: 'warn' }, t('detail.not_found')),
        h('button', { type: 'button', onclick: closeDetail }, t('common.close'))));
      return;
    }
  }
  if (state.detailId === id) renderDetail();
  $('#detail .close')?.focus();
}

function closeDetail() {
  history.replaceState(null, '', location.pathname + location.search);
  closeDetailView();
}

function closeDetailView() {
  const box = $('#detail');
  if (box.hidden) return;
  box.hidden = true;
  box.replaceChildren();
  state.detailId = null;
  document.body.classList.remove('modal-open');
}

function criteriaList(items, terms, limit) {
  const shown = limit ? items.slice(0, limit) : items;
  return h('ul', { class: 'criteria' }, shown.map((c) => h('li', {}, highlight(c, terms))));
}

function sitesByRegion(sites) {
  const groups = {};
  for (const s of sites || []) for (const r of (s.regions?.length ? s.regions : ['unknown'])) (groups[r] ||= []).push(s);
  return Object.entries(groups).sort().map(([r, list]) => h('div', { class: 'site-group' },
    h('h4', {}, r === 'unknown' ? t('trial.region_unknown') : regionName(r)),
    h('ul', {}, list.map((s) => h('li', {}, [s.name, s.city].filter(Boolean).join(' — '))))));
}

function contactList(contacts) {
  if (!contacts?.length) return h('p', { class: 'muted' }, t('detail.no_contacts'));
  return h('ul', { class: 'contacts' }, contacts.map((c) => h('li', {},
    h('strong', {}, c.name || '—'), c.role ? ` (${c.role})` : '',
    c.phone ? [' · ', h('a', { href: `tel:${String(c.phone).replace(/[^\d+]/g, '')}` }, c.phone)] : null,
    c.email && /^[^\s@<>]+@[^\s@<>]+$/.test(c.email) ? [' · ', h('a', { href: `mailto:${c.email}` }, c.email)] : null)));
}

function simplifyBlock(tr) {
  const key = `${tr.trial_id}|${state.lang}`;
  const s = state.summaries[key];
  if (BROWSER) return null; // AI summaries need the local app's model
  if (!llmActive()) return state.mode === 'patient' ? h('p', { class: 'hint' }, t('detail.simplify_needs_ai')) : null;
  if (!s) return h('button', { type: 'button', onclick: () => doSimplify(tr.trial_id) }, t('detail.simplify'));
  if (s.loading) return h('p', { class: 'status busy' }, t('detail.simplifying'));
  if (s.error) return h('p', { class: 'warn' }, s.error);
  return h('div', { class: 'ai-box' },
    h('p', { class: 'ai-label' }, t('detail.simplify_label')),
    h('h4', {}, t('detail.ai_what')), h('p', {}, s.what_is_tested),
    h('h4', {}, t('detail.ai_who')), h('p', {}, s.who_it_is_for),
    h('h4', {}, t('detail.ai_involves')), h('p', {}, s.what_taking_part_involves));
}

async function doSimplify(id) {
  const key = `${id}|${state.lang}`;
  state.summaries[key] = { loading: true };
  renderDetail();
  try {
    state.summaries[key] = await api('/api/simplify', { body: { trial_id: id, lang: state.lang } });
  } catch (e) {
    state.summaries[key] = { error: t(e.detail === 'llm_unavailable' ? 'error.llm_unavailable' : 'error.simplify') };
  }
  if (state.detailId === id) renderDetail();
}

function renderDetail() {
  const tr = state.trials[state.detailId];
  if (!tr) return;
  const c = state.resultById[tr.trial_id];
  const clinician = state.mode === 'clinician';
  const hasGreek = !!(tr.title_el || tr.summary_el || tr.inclusion_el?.length);
  const greek = isGreekUI() && hasGreek && !state.detailEnglish;
  const L = (base) => (greek && tr[`${base}_el`]?.length ? tr[`${base}_el`] : tr[`${base}_en`]);
  const terms = [...(c?.matched_terms || []), ...(clinician && state.form?.stage ? [state.form.stage] : [])];
  const inclusion = L('inclusion') || [];
  const exclusion = L('exclusion') || [];
  const ids = [tr.nct_id, tr.euct_id].filter(Boolean).join(' · ');

  const eligibility = clinician ? [
    h('h3', {}, t('detail.criteria')),
    h('h4', {}, t('detail.inclusion')), inclusion.length ? criteriaList(inclusion, terms) : h('p', { class: 'muted' }, '—'),
    h('h4', {}, t('detail.exclusion')), exclusion.length ? criteriaList(exclusion, terms) : h('p', { class: 'muted' }, '—'),
  ] : [
    h('h3', {}, t('detail.requirements')),
    h('p', { class: 'hint' }, t('detail.requirements_hint')),
    h('h4', {}, t('detail.inclusion')), inclusion.length ? criteriaList(inclusion, terms, 5) : h('p', { class: 'muted' }, '—'),
    h('h4', {}, t('detail.exclusion')), exclusion.length ? criteriaList(exclusion, terms, 5) : h('p', { class: 'muted' }, '—'),
    inclusion.length > 5 || exclusion.length > 5 ? h('details', {}, h('summary', {}, t('detail.all_criteria')),
      h('h4', {}, t('detail.inclusion')), criteriaList(inclusion, terms),
      h('h4', {}, t('detail.exclusion')), criteriaList(exclusion, terms)) : null,
  ];

  $('#detail').replaceChildren(h('div', { class: 'detail-inner' },
    h('div', { class: 'detail-top' },
      h('button', { type: 'button', class: 'close', onclick: closeDetail, 'aria-label': t('common.close') }, '×'),
      isGreekUI() && hasGreek ? h('button', { type: 'button', class: 'link', onclick: () => {
        state.detailEnglish = !state.detailEnglish; renderDetail(); } },
      t(state.detailEnglish ? 'detail.show_greek' : 'detail.show_english')) : null),
    h('h2', { id: 'detail-title' }, (greek && tr.title_el) || tr.brief_title_en || tr.title_en || tr.trial_id),
    clinician && tr.title_en && tr.title_en !== tr.brief_title_en && !greek ? h('p', { class: 'muted' }, tr.title_en) : null,
    h('p', { class: 'meta' },
      h('span', { class: `badge status-${tr.status_tag}` }, t(`status.${tr.status_tag}`)), ' ',
      phaseLabel(tr.phase, tr.study_type), ' · ', ids, ' · ', t('detail.last_updated', { date: tr.last_updated || '?' })),
    isGreekUI() ? h('p', { class: 'lang-note' }, t(greek ? 'detail.official_greek' : hasGreek ? 'detail.showing_english' : 'detail.english_only')) : null,
    h('p', { class: 'note' }, t(BROWSER ? 'detail.verify_browser' : 'detail.verify')),
    tr.status_conflict ? h('p', { class: 'warn' }, t('flag.status_conflict')) : null,
    h('section', {}, h('h3', {}, t('detail.summary')), h('p', {}, L('summary') || '—'),
      !clinician && phaseExplain(tr.phase, tr.study_type) ? h('p', { class: 'hint' }, phaseExplain(tr.phase, tr.study_type)) : null,
      simplifyBlock(tr)),
    h('section', {},
      h('h3', {}, t('detail.about')),
      h('dl', {},
        h('dt', {}, t('detail.conditions')), h('dd', {}, (L('conditions') || []).join('; ') || '—'),
        h('dt', {}, t('detail.interventions')), h('dd', {}, (tr.interventions || []).join('; ') || '—'),
        h('dt', {}, t('detail.ages')), h('dd', {}, ageRange(tr.min_age_years, tr.max_age_years),
          tr.age_is_approximate ? ` (${t('flag.age_approximate')})` : ''),
        h('dt', {}, t('detail.sex')), h('dd', {}, t(`trial_sex.${tr.sex || 'all'}`)),
        clinician ? [h('dt', {}, t('detail.sponsor')), h('dd', {}, tr.sponsor || '—'),
          h('dt', {}, t('detail.study_type')), h('dd', {}, tr.study_type || '—'),
          h('dt', {}, t('detail.healthy')), h('dd', {}, tr.healthy_volunteers == null ? '—'
            : t(tr.healthy_volunteers ? 'common.yes' : 'common.no'))] : null)),
    h('section', {}, eligibility, noticeList(c?.notices),
      tr.eligibility_split_ok === false ? h('p', { class: 'hint' }, t('detail.criteria_unsplit')) : null),
    h('section', {}, h('h3', {}, t('detail.sites')), sitesByRegion(tr.sites_gr)),
    h('section', {}, h('h3', {}, t('detail.contacts')), contactList(tr.contacts)),
    h('section', {}, h('h3', {}, t('detail.registry')),
      h('ul', {}, Object.entries(tr.urls || {}).map(([src, url]) => h('li', {}, extLink(url, t(`detail.open_${src}`))))),
      h('p', { class: 'hint' }, t('detail.share', { link: `#trial=${tr.trial_id}` }))),
  ));
}

// --- wiring ---------------------------------------------------------------------------------------

function renderAll() {
  applyStatic();
  renderLlmButton();
  renderFreshness();
  if (state.form) renderReview();
  renderResults();
  if (state.detailId && state.trials[state.detailId]) renderDetail();
  renderLlmDialog();
}

function init() {
  for (const b of $$('[data-lang]')) b.addEventListener('click', () => setLang(b.dataset.lang));
  for (const b of $$('[data-mode]')) b.addEventListener('click', () => {
    state.mode = b.dataset.mode; prefs.set('mode', state.mode); renderAll(); });
  $('#llm-button').addEventListener('click', openLlmDialog);
  $('#llm-button').hidden = BROWSER; // the search pack (step 6c) will use this button on the static site
  $('#analyse').addEventListener('click', analyse);
  $('#description').addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) analyse(); });
  $('#detail').addEventListener('click', (e) => { if (e.target.id === 'detail') closeDetail(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#detail').hidden) closeDetail(); });
  window.addEventListener('hashchange', route);
  setLang(state.lang).then(refreshStatus).then(route);
}

init();
