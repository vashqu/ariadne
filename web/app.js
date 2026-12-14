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

// Like el.replaceChildren(...), with h()'s rules: nested lists are flattened; null, undefined, false and '' are skipped
// (replaceChildren would print them as "[object HTMLParagraphElement]" or "null").
function fill(el, ...kids) {
  el.replaceChildren(...kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false && k !== '')
    .map((k) => (k instanceof Node ? k : document.createTextNode(String(k)))));
}

// A string with registry links: {ctgov} and {ctis} become links (never HTML from the string itself).
const REGISTRY_LINKS = {
  ctgov: ['https://clinicaltrials.gov', 'ClinicalTrials.gov'],
  ctis: ['https://euclinicaltrials.eu', 'CTIS'],
};

const prefs = {
  get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode: preferences just aren't kept */ } },
  remove(k) { try { localStorage.removeItem(k); } catch { /* as above */ } },
};

const state = {
  lang: prefs.get('lang', 'el') === 'en' ? 'en' : 'el',
  mode: prefs.get('mode', 'patient') === 'clinician' ? 'clinician' : 'patient',
  llmOn: prefs.get('llm', 'on') !== 'off',
  strings: {}, status: undefined, // undefined: not loaded yet; null: server unreachable
  parsed: null, form: null, results: null, resultById: {},
  trials: {}, detailId: null, detailEnglish: false, summaries: {},
  pull: null, analysing: false,
  // the static site's optional search pack (DESIGN §7): status none | loading | ready
  pack: { available: false, bytes: 0, saved: false, status: 'none', mode: null, progress: null, error: null,
    loading: null, on: prefs.get('pack', 'on') !== 'off', noteHidden: prefs.get('pack_note', '') === 'hidden',
    intro: false }, // intro: the choice shown over the page on the first visit
};

// --- server --------------------------------------------------------------------------------------

let engine = null;

async function browserApi(path, body) {
  engine ||= import('./engine/engine.js').then((m) => m.createBrowserEngine('data/'));
  engine.catch(() => { engine = null; }); // retry on the next call (e.g. after a network error)
  const e = await engine;
  if (path === '/api/status') return e.status();
  if (path === '/api/parse') return e.parse(body, body?.pack && pack ? { translate: pack.translate } : {});
  if (path === '/api/search') {
    if (!packReady()) return e.search(body);
    try { return await e.search(body, { encode: pack.encode }); } catch { return e.search(body); } // keyword search only
  }
  if (path === '/api/suggestions') return e.suggestions();
  if (path === '/api/convert') return e.convert(body);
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
  for (const el of $$('[data-i18n-links]')) {
    fill(el, t(el.dataset.i18nLinks).split(/(\{ctgov\}|\{ctis\})/).map((part) => {
      const link = REGISTRY_LINKS[part.slice(1, -1)];
      return link ? extLink(link[0], link[1]) : part;
    }));
  }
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
  if (BROWSER) { renderPackButton(); return; }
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
  fill(p,
    t('data.updated', { date: s.data_last_updated || '?' }), ' ',
    h('span', { class: 'muted' }, t('data.per_source', {
      ctgov: (dates.ctgov || '?').slice(0, 10), ctis: (dates.ctis || '?').slice(0, 10) })),
    s.data_stale ? h('strong', {}, ' ', t('data.stale')) : null,
  );
}

function renderLlmDialog() {
  if (BROWSER) { renderPackDialog(); return; }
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
  if (!BROWSER) await refreshStatus();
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

// --- search pack (static site, DESIGN §7) --------------------------------------------------------

let pack = null; // engine/pack.js, when the site offers the search pack
const MB = (bytes) => Math.round(bytes / 1e6);
const packReady = () => state.pack.status === 'ready' && state.pack.on;
// All iOS browsers use Safari's engine, which reloads a tab that uses too much memory (iPadOS reports a Mac).
const IOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

// Set while the models are loading or loaded, cleared when the page closes normally. Found on the next visit, it
// means the browser ended the page with the models in memory (iOS does that, then reloads the tab): say so, and
// stop starting a saved pack by itself on this device, which would end the same way on every visit.
const PACK_RUNNING = 'pack_running';
const PACK_MEMORY = 'pack_memory'; // 'low': this device ended the page while the models were loaded

function packEnded() {
  prefs.remove(PACK_RUNNING);
  if (state.pack.status === 'ready') prefs.remove(PACK_MEMORY); // it worked this time
}

async function initPack() {
  if (!BROWSER) return;
  try {
    const { createPack } = await import('./engine/pack.js');
    const p = createPack('pack.json');
    const m = await p.manifest();
    if (!m) return;
    pack = p;
    Object.assign(state.pack, { available: true, bytes: m.bytes, saved: await p.saved() });
  } catch { return; }
  if (prefs.get(PACK_RUNNING, '')) {
    prefs.remove(PACK_RUNNING);
    prefs.set(PACK_MEMORY, 'low');
    state.pack.reloaded = true;
  }
  state.pack.lowMemory = prefs.get(PACK_MEMORY, '') === 'low';
  if (state.pack.lowMemory) state.pack.on = false; // not started by itself, so the switch shows off; ticking it tries again
  renderAll();
  if (state.pack.reloaded) openPackDialog(); // explain why the models aren't on
  else if (state.pack.saved && state.pack.on) startPack('saved'); // ready before typing
  else if (prefs.get('pack_intro', '') !== 'seen' && !state.pack.saved && !state.detailId) openPackIntro();
}

function openPackDialog() {
  const d = $('#llm-dialog');
  if (!d.open) d.showModal();
  renderPackDialog();
}

// First visit: the choice over the page, once. Closing it in any way (Not now, Close, Esc) counts as seen; the
// note in step 2 still explains it for a Greek description, until its own "Not now".
function openPackIntro() {
  state.pack.intro = true;
  const d = $('#llm-dialog');
  if (!d.open) d.showModal();
  renderPackDialog();
}

function endPackIntro() {
  if (!state.pack.intro) return;
  state.pack.intro = false;
  prefs.set('pack_intro', 'seen');
}

// mode: session (memory only) | save (download and keep in this browser) | saved (load what was kept)
function startPack(mode) {
  const s = state.pack;
  if (!pack || s.status !== 'none') return;
  s.on = true;
  prefs.set('pack', 'on');
  prefs.set('pack_intro', 'seen'); // chosen: never ask on arrival again
  Object.assign(s, { status: 'loading', mode, progress: null, error: null, reloaded: false });
  prefs.set(PACK_RUNNING, String(Date.now()));
  renderPack();
  s.loading = pack.load(mode, (p) => { s.progress = p; renderPack(); }).then(() => {
    s.status = 'ready';
    if (mode === 'save') s.saved = true;
    renderAll();
    // a Greek description already analysed without the pack: analyse it again with it
    if (!state.analysing && state.form?.mode === 'no-model' && state.form.language === 'el' && $('#description').value.trim()) analyse();
  }, async (e) => {
    prefs.remove(PACK_RUNNING);
    s.status = 'none';
    s.error = e.code || 'load';
    if (mode !== 'session') s.saved = await pack.saved();
    renderAll();
  });
}

async function deletePack() {
  if (!confirm(t('pack.delete_confirm', { mb: MB(state.pack.bytes) }))) return;
  await pack.remove();
  prefs.remove(PACK_RUNNING);
  Object.assign(state.pack, { saved: false, status: 'none', mode: null, progress: null, error: null });
  renderAll();
}

function hidePackNote() {
  state.pack.noteHidden = true;
  prefs.set('pack_note', 'hidden');
  renderPack();
}

// What the pack is doing and what can be done, for the dialog and (shorter) for the note in step 2.
function packStatus(inDialog) {
  const s = state.pack;
  const mb = MB(s.bytes);
  if (s.status === 'loading') {
    const p = s.progress;
    const downloading = p?.phase === 'download';
    const label = downloading ? t('pack.downloading', { done: MB(p.loaded), total: MB(p.total) })
      : s.mode === 'saved' && (!p || p.loaded < p.total) ? t('pack.loading_saved') : t('pack.preparing');
    return [h('p', { class: 'status busy' }, label),
      h('progress', { max: 1, value: downloading ? p.loaded / p.total : null, 'aria-label': label }),
      s.mode !== 'saved' ? h('div', { class: 'actions' },
        h('button', { type: 'button', onclick: () => pack.cancel() }, t('pack.cancel'))) : null];
  }
  const error = s.error ? h('p', { class: s.error === 'cancelled' ? 'muted' : 'warn' }, t(`pack.error_${s.error}`, { mb }))
    : s.reloaded ? h('p', { class: 'warn' }, t('pack.memory_reloaded'))
      : s.lowMemory && s.status === 'none' ? h('p', { class: 'warn' }, t('pack.memory_low'))
        : IOS && s.status === 'none' && !s.saved ? h('p', { class: 'muted' }, t('pack.ios')) : null;
  if (s.saved || s.status === 'ready') {
    if (!inDialog) return error;
    return [error, h('p', {}, s.saved ? t('pack.saved', { mb }) : t('pack.ready_session')),
      s.saved ? h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'danger', onclick: deletePack }, t('pack.delete'))) : null];
  }
  return [error, h('div', { class: 'actions' },
    h('button', { type: 'button', class: 'primary', onclick: () => startPack('session') }, t('pack.use_session')),
    h('button', { type: 'button', onclick: () => startPack('save') }, t('pack.save')),
    // remembered right away: the dialog's 'close' event comes later, and a reload in between would lose it
    inDialog ? (s.intro ? h('button', { type: 'button', onclick: () => { endPackIntro(); $('#llm-dialog').close(); } },
      t('pack.not_now')) : null)
      : h('button', { type: 'button', onclick: hidePackNote }, t('pack.not_now')))];
}

// The note in step 2: only for a Greek description analysed without the pack, and never pushed again after "Not now".
function packNoteVisible() {
  const s = state.pack;
  const f = state.form;
  if (!BROWSER || !s.available || f?.language !== 'el' || f.mode !== 'no-model') return false;
  return s.status === 'loading' ? s.mode !== 'saved' : s.status === 'none' && !s.saved && (!s.noteHidden || !!s.error);
}

function renderPackNote() {
  const box = $('#pack-note');
  if (!box) return;
  const show = packNoteVisible();
  box.hidden = !show;
  fill(box, show ? [h('p', {}, t('pack.note')), packStatus(false)] : null);
}

function renderPackButton() {
  const b = $('#llm-button');
  const s = state.pack;
  b.hidden = !s.available;
  const p = s.progress;
  b.textContent = s.status === 'loading'
    ? t('pack.button_loading', { pct: p?.phase === 'download' ? Math.floor((100 * p.loaded) / p.total) : 100 })
    : packReady() ? t('pack.button_on') : s.saved || s.status === 'ready' ? t('pack.button_off') : t('pack.button_none');
  b.classList.toggle('on', packReady());
  b.classList.remove('warn');
}

function renderPackDialog() {
  const d = $('#llm-dialog');
  if (!d.open) return;
  const s = state.pack;
  fill(d, h('div', { class: 'dialog-inner' },
    h('h2', { id: 'llm-title' }, t('pack.title')),
    h('p', {}, t('pack.note')),
    s.saved || s.status === 'ready' ? h('label', { class: 'switch' },
      h('input', { type: 'checkbox', checked: s.on, onchange: (e) => {
        s.on = e.target.checked;
        prefs.set('pack', s.on ? 'on' : 'off');
        if (s.on && s.status === 'none' && s.saved) startPack('saved');
        renderAll(); } }),
      ' ', t('pack.use')) : null,
    h('div', { class: 'llm-status' }, packStatus(true)),
    h('p', { class: 'muted' }, t('pack.models')),
    s.intro && s.status === 'none' && !s.saved ? null // "Not now" closes it
      : h('div', { class: 'actions' }, h('button', { type: 'button', onclick: () => d.close() }, t('common.close'))),
  ));
}

// Progress updates touch only the pack's own elements, so nothing being typed in the form is re-rendered.
function renderPack() {
  renderPackButton();
  renderPackDialog();
  renderPackNote();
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
  state.analysing = true;
  if (BROWSER && state.pack.on && state.pack.status === 'loading' && state.pack.mode === 'saved') {
    setStatus('#analyse-status', t('pack.loading_saved'), 'busy'); // a few seconds; worth waiting for
    await state.pack.loading.catch(() => {});
  }
  const withPack = BROWSER && packReady();
  setStatus('#analyse-status', useLlm ? t('describe.analysing_llm') : withPack ? t('pack.translating')
    : state.status?.opus_mt_cached === false ? t('describe.analysing_download', { gb: state.status.llm?.opus_mt_gb ?? 0.6 })
      : t('describe.analysing'), 'busy');
  try {
    let r;
    try {
      r = await api('/api/parse', { body: { text, use_llm: useLlm, pack: withPack } });
    } catch (e) {
      if (!withPack) throw e;
      pack.unload(); // the pack failed on this device: say so, and analyse without it
      Object.assign(state.pack, { status: 'none', error: 'load' });
      renderPack();
      r = await api('/api/parse', { body: { text, use_llm: false } });
    }
    state.parsed = r;
    state.form = mergeForm(state.form, r, useLlm);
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
    state.analysing = false;
  }
}

const LISTS = ['conditions', 'negated', 'biomarkers', 'prior_treatments'];
const SCALARS = ['age', 'sex', 'region', 'stage', 'ecog', 'prior_lines'];

// The form exists from the start, so the fields can be filled in without a description. `user` remembers what the
// person set themselves; Analyse (again) only replaces what came from an earlier analysis.
function emptyForm() {
  return {
    text_en: '', age: null, sex: '', region: '', stage: '', ecog: null, prior_lines: null,
    conditions: [], negated: [], biomarkers: [], prior_treatments: [], phases: [], include_closed: false,
    sources: {}, language: null, glossary: [], mode: null, fallback: null, aiSkipped: false,
    user: { scalars: new Set(), items: Object.fromEntries(LISTS.map((k) => [k, []])) },
    aliases: Object.fromEntries(LISTS.map((k) => [k, {}])), // English value → the Greek it was converted from
  };
}

const lower = (x) => x.toLowerCase();

function mergeForm(old, r, askedLlm) {
  const p = r.profile;
  const f = { ...old, sources: {} };
  for (const k of SCALARS) {
    const value = ['sex', 'region', 'stage'].includes(k) ? (p[k] || '') : p[k];
    if (old.user.scalars.has(k)) { if (old.sources[k]) f.sources[k] = old.sources[k]; } else {
      f[k] = value;
      if (r.sources[k]) f.sources[k] = r.sources[k];
    }
  }
  for (const k of LISTS) {
    const mine = old.user.items[k];
    const seen = new Set(mine.map(lower));
    f[k] = [...mine, ...p[k].filter((x) => !seen.has(lower(x)))];
    if (r.sources[k] && p[k].length) f.sources[k] = r.sources[k];
  }
  f.text_en = p.text_en;
  if (r.sources.text_en) f.sources.text_en = r.sources.text_en;
  return Object.assign(f, { language: r.language, glossary: r.glossary, mode: r.mode, fallback: r.fallback,
    aiSkipped: state.llmOn && !askedLlm && !BROWSER });
}

// --- step 2: review -------------------------------------------------------------------------------

function sourceBadge(field) {
  const src = state.form?.sources?.[field];
  const key = { regex: 'source.text', dictionary: 'source.text', llm: 'source.ai', rule: 'source.rule', 'opus-mt': 'source.mt',
    glossary: 'source.glossary' }[src];
  return key ? h('span', { class: `badge src-${src}` }, t(key)) : null;
}

const GREEK_LETTER = /[α-ωά-ώΑ-ΩΆ-Ώ]/u;

function addItem(key, value, original = null) {
  const f = state.form;
  if (!value || f[key].some((x) => lower(x) === lower(value))) return;
  f[key].push(value);
  f.user.items[key].push(value);
  if (original && lower(original) !== lower(value)) f.aliases[key][value] = original;
}

function removeItem(key, i) {
  const f = state.form;
  const [value] = f[key].splice(i, 1);
  f.user.items[key] = f.user.items[key].filter((x) => x !== value);
  delete f.aliases[key][value];
}

let pendingAdds = Promise.resolve(); // entries still being converted; Search waits for them

// Greek typed into a field is converted like the description (glossary + official CTIS names; Opus-MT in the
// local app when words remain); the entry shows "original → English" so it can be removed if wrong.
async function addTyped(key, value) {
  if (!GREEK_LETTER.test(value)) { addItem(key, value); return; }
  try {
    const r = await api('/api/convert', { body: { text: value } });
    if (r.changed) addItem(key, r.text, value); else addItem(key, value);
  } catch {
    addItem(key, value);
  }
}

// Condition / treatment names from the trials (/api/suggestions), loaded once on first use.
let suggestions = null;
function loadSuggestions() {
  suggestions ||= api('/api/suggestions').then((s) => {
    const prep = (rows) => rows.map(([name, count, english]) => ({
      name, count, english: english || null,
      words: stripForMatch(name).split(/[^\p{L}\p{N}]+/u).filter(Boolean),
    }));
    return { conditions: prep(s.conditions), treatments: prep(s.treatments) };
  });
  suggestions.catch(() => { suggestions = null; });
  return suggestions;
}
const stripForMatch = (s) => s.normalize('NFKD').replace(/\p{Mn}/gu, '').toLowerCase().replaceAll('ς', 'σ');

// Every typed word must start some word of the name ("myel" → "Multiple Myeloma", "μυελ" → "Πολλαπλό μυέλωμα");
// most-used names first.
function matchSuggestions(rows, query) {
  const words = stripForMatch(query).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  if (!words.length || words.join('').length < 2) return [];
  return rows.filter((r) => words.every((w) => r.words.some((x) => x.startsWith(w))))
    .sort((a, b) => b.count - a.count || a.name.length - b.name.length).slice(0, 8);
}

// A list field (chips). With `source` ('conditions' | 'treatments'), the input is a combobox: a dropdown of names from
// the trials narrows as you type; arrows + Enter pick one, Enter alone adds what was typed.
function chipField(key, labelKey, hintKey, source = null) {
  const f = state.form;
  const label = t(labelKey);
  const listId = `${key}-options`;
  const list = h('ul', { class: 'chips' });
  const input = h('input', { type: 'text', autocomplete: 'off', placeholder: t('chips.add'),
    'aria-label': t('chips.add_to', { field: label }),
    role: source ? 'combobox' : null, 'aria-autocomplete': source ? 'list' : null,
    'aria-expanded': source ? 'false' : null, 'aria-controls': source ? listId : null });
  const box = source ? h('ul', { id: listId, class: 'options', role: 'listbox', 'aria-label': label, hidden: true }) : null;
  let options = [];
  let active = -1;

  const chip = (v) => (f.aliases[key][v] ? `${f.aliases[key][v]} → ${v}` : v);
  const draw = () => list.replaceChildren(...f[key].map((v, i) => h('li', { class: 'chip' }, chip(v),
    h('button', { type: 'button', class: 'chip-x', 'aria-label': t('chips.remove', { item: chip(v) }),
      onclick: () => { removeItem(key, i); draw(); input.focus(); } }, '×'))));
  const close = () => {
    if (!box) return;
    box.hidden = true;
    active = -1;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  };
  const show = async () => {
    if (!source) return;
    const query = input.value;
    const rows = await loadSuggestions().then((s) => s[source]).catch(() => []);
    if (input.value !== query) return; // typed on meanwhile
    options = matchSuggestions(rows, query);
    if (!options.length) { close(); return; }
    if (active >= options.length) active = options.length - 1;
    box.replaceChildren(...options.map((o, i) => h('li', {
      id: `${listId}-${i}`, role: 'option', class: 'option', 'aria-selected': i === active ? 'true' : 'false',
      onmousedown: (e) => { e.preventDefault(); pick(o); },
    }, h('span', { class: 'option-name' }, o.name, o.english ? h('span', { class: 'muted' }, ` · ${o.english}`) : null),
    h('span', { class: 'option-count' }, t('suggest.trials', { n: o.count })))));
    box.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    if (active >= 0) input.setAttribute('aria-activedescendant', `${listId}-${active}`);
    else input.removeAttribute('aria-activedescendant');
  };
  const pick = (o) => {
    if (o.english) addItem(key, o.english, o.name); else addItem(key, o.name);
    input.value = '';
    close();
    draw();
  };
  const commit = () => {
    const v = input.value.trim().replace(/[,;]$/, '').trim();
    input.value = '';
    close();
    if (v) pendingAdds = pendingAdds.then(() => addTyped(key, v)).then(draw);
  };
  input.addEventListener('input', () => { active = -1; show(); });
  input.addEventListener('focus', () => { if (source) loadSuggestions().catch(() => {}); });
  input.addEventListener('keydown', (e) => {
    if (box && !box.hidden && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault();
      const n = options.length;
      active = e.key === 'ArrowDown' ? (active + 1) % n : (active <= 0 ? n - 1 : active - 1);
      show();
    } else if (e.key === 'Escape') {
      close();
    } else if (e.key === 'Enter' || e.key === ',' || e.key === ';') {
      e.preventDefault();
      if (active >= 0 && options[active]) pick(options[active]); else commit();
    }
  });
  input.addEventListener('blur', commit);
  draw();
  return h('div', { class: 'field' }, h('div', { class: 'label' }, label, ' ', sourceBadge(key)), list,
    h('div', { class: 'combo' }, input, box), hintKey ? h('p', { class: 'hint' }, t(hintKey)) : null);
}

function renderReview() {
  const sec = $('#step-review');
  const f = state.form;
  if (!f) { sec.hidden = true; return; }
  sec.hidden = false;
  const clinician = state.mode === 'clinician';
  const regions = Object.keys(state.status?.regions || {});
  const analysed = f.mode !== null;
  const notes = [];
  if (f.aiSkipped) notes.push(t('review.ai_off_unavailable'));
  if (f.fallback) notes.push(t(`review.fallback_${f.fallback}`));
  if (f.mode === 'no-llm') notes.push(t('review.no_llm_fields'));
  if (f.mode === 'no-model') notes.push(t('review.no_model_fields'));
  const noModel = f.mode === 'no-model';
  const mine = (k) => f.user.scalars.add(k);

  const numInput = (key, attrs) => h('input', { type: 'number', inputmode: 'numeric', value: num(f[key]), ...attrs,
    oninput: (e) => { mine(key); f[key] = e.target.value === '' || !e.target.validity.valid ? null : Number(e.target.value); } });

  fill(sec,
    h('h2', { id: 'review-title' }, h('span', { class: 'step' }, '2'), ' ', t('review.title')),
    h('p', { class: 'hint' }, t(!analysed ? 'review.start_hint' : noModel ? 'review.hint_browser' : 'review.hint')),
    notes.map((n) => h('p', { class: 'note' }, n)),
    h('div', { id: 'pack-note', class: 'pack-note', hidden: true }),
    h('div', { class: 'field' },
      h('label', { for: 'text-en', class: 'label' }, t(f.language === 'el' && !noModel ? 'review.translation' : 'review.text'), ' ',
        sourceBadge('text_en')),
      h('textarea', { id: 'text-en', rows: analysed ? 4 : 2, autocomplete: 'off', spellcheck: 'false', value: f.text_en,
        oninput: (e) => { f.text_en = e.target.value; } }),
      f.language === 'el' ? h('p', { class: 'hint' }, t(noModel ? 'review.search_text_hint' : 'review.translation_hint')) : null),
    f.glossary?.length ? h('details', { class: 'glossary' }, h('summary', {},
      t(noModel ? 'review.glossary_terms' : 'review.glossary', { n: f.glossary.length })),
      h('ul', {}, f.glossary.map((g) => h('li', {}, g)))) : null,
    h('div', { class: 'row' },
      h('div', { class: 'field small' }, h('label', { for: 'age', class: 'label' }, t('review.age'), ' ', sourceBadge('age')),
        numInput('age', { id: 'age', min: 0, max: 120, step: 'any' })),
      h('div', { class: 'field small' }, h('label', { for: 'sex', class: 'label' }, t('review.sex'), ' ', sourceBadge('sex')),
        h('select', { id: 'sex', onchange: (e) => { mine('sex'); f.sex = e.target.value; } },
          ['', 'female', 'male'].map((v) => h('option', { value: v, selected: f.sex === v }, t(`sex.${v || 'unknown'}`))))),
      h('div', { class: 'field' }, h('label', { for: 'region', class: 'label' }, t('review.region'), ' ', sourceBadge('region')),
        h('select', { id: 'region', onchange: (e) => { mine('region'); f.region = e.target.value; } },
          h('option', { value: '', selected: !f.region }, t('review.region_all')),
          regions.map((r) => h('option', { value: r, selected: f.region === r }, regionName(r)))))),
    chipField('conditions', 'review.conditions', null, 'conditions'),
    chipField('negated', 'review.negated', 'review.negated_hint'),
    clinician ? [
      chipField('biomarkers', 'review.biomarkers'),
      chipField('prior_treatments', 'review.prior_treatments', null, 'treatments'),
      h('div', { class: 'row' },
        h('div', { class: 'field' }, h('label', { for: 'stage', class: 'label' }, t('review.stage'), ' ', sourceBadge('stage')),
          h('input', { id: 'stage', type: 'text', autocomplete: 'off', value: f.stage,
            oninput: (e) => { mine('stage'); f.stage = e.target.value; } })),
        h('div', { class: 'field small' }, h('label', { for: 'ecog', class: 'label' }, 'ECOG', ' ', sourceBadge('ecog')),
          h('select', { id: 'ecog', onchange: (e) => { mine('ecog'); f.ecog = e.target.value === '' ? null : Number(e.target.value); } },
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
  renderPackNote();
}

async function runSearch() {
  await pendingAdds;
  const f = state.form;
  const withGreek = (k) => [...new Set([...f[k], ...f[k].map((v) => f.aliases[k][v]).filter(Boolean)])];
  const body = {
    text_en: f.text_en, conditions: withGreek('conditions'), biomarkers: withGreek('biomarkers'),
    prior_treatments: withGreek('prior_treatments'), negated: withGreek('negated'), age: f.age ?? null, sex: f.sex || null, regions: f.region ? [f.region] : null,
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
  fill(sec,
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

// The public site has no named people (pages/build.py public_trials): it points to the registry for them.
function contactList(contacts) {
  const registry = BROWSER ? h('p', { class: 'hint' }, t('detail.contacts_registry')) : null;
  if (!contacts?.length) return registry || h('p', { class: 'muted' }, t('detail.no_contacts'));
  return h('div', {}, h('ul', { class: 'contacts' }, contacts.map((c) => h('li', {},
    h('strong', {}, c.name || '—'), c.role ? ` (${c.role})` : '',
    c.phone ? [' · ', h('a', { href: `tel:${String(c.phone).replace(/[^\d+]/g, '')}` }, c.phone)] : null,
    c.email && /^[^\s@<>]+@[^\s@<>]+$/.test(c.email) ? [' · ', h('a', { href: `mailto:${c.email}` }, c.email)] : null))),
  registry);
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
  $('#llm-dialog').addEventListener('close', () => { if (BROWSER) endPackIntro(); });
  if (BROWSER) { // a normal close, reload or navigation: not the browser ending the page (see PACK_RUNNING)
    addEventListener('pagehide', packEnded);
    addEventListener('pageshow', (e) => { if (e.persisted && state.pack.status !== 'none') prefs.set(PACK_RUNNING, String(Date.now())); });
  }
  $('#llm-button').hidden = BROWSER; // on the static site: the search pack's button, once pack.json is found
  $('#analyse').addEventListener('click', analyse);
  $('#description').addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) analyse(); });
  $('#detail').addEventListener('click', (e) => { if (e.target.id === 'detail') closeDetail(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#detail').hidden) closeDetail(); });
  window.addEventListener('hashchange', route);
  state.form = emptyForm();
  setLang(state.lang).then(refreshStatus).then(route).then(initPack);
}

init();
