// ARIADNE's search engine in the browser (DESIGN §10 step 6): the static site's answer to the local server's
// /api/status, /api/parse, /api/search and /api/trial/<id>, with the same JSON. Everything runs on this device; the
// only network requests are for the site's own data files (data/), never with any text from the user.
import { initRegions } from './demographics.js';
import { compileSpecs, initGlossary, toEnglish } from './glossary.js';
import { isGreek } from './demographics.js';
import { initNegation } from './negation.js';
import { parseNoModel, parseTranslated, profileQueries } from './parse.js';
import { defaultWarnTerms, search } from './search.js';
import { initText } from './text.js';

const get = (t, k, d) => (Object.hasOwn(t, k) ? t[k] : d); // Python dict.get(k, d)
const httpError = (status, detail) => Object.assign(new Error(`HTTP ${status}`), { status, detail });
const shortText = (s, n = 420) => {
  if (!s) return null;
  s = s.split(/\s+/u).filter(Boolean).join(' ');
  const cps = Array.from(s);
  if (cps.length <= n) return s;
  const cut = cps.slice(0, n).join('');
  const i = cut.lastIndexOf(' ');
  return `${i >= 0 ? cut.slice(0, i) : cut} …`;
};

// One search result for the list view, as api/app.py card().
function card(r) {
  const t = r.trial;
  const regions = new Set();
  for (const s of t.sites_gr || []) for (const x of s.regions || []) regions.add(x);
  return {
    trial_id: t.trial_id, title_en: t.brief_title_en || t.title_en || null, title_el: get(t, 'title_el', null),
    summary_en: shortText(t.summary_en), summary_el: shortText(t.summary_el),
    conditions_en: (t.conditions_en || []).slice(0, 5), conditions_el: (t.conditions_el || []).slice(0, 5),
    phase: get(t, 'phase', []), study_type: get(t, 'study_type', null), status_tag: get(t, 'status_tag', null),
    sex: get(t, 'sex', 'all'), min_age_years: get(t, 'min_age_years', null), max_age_years: get(t, 'max_age_years', null),
    regions: [...regions].sort(), sources: get(t, 'sources', []), urls: get(t, 'urls', {}),
    last_updated: get(t, 'last_updated', null),
    score: r.score, bm25_rank: r.bm25_rank, dense_rank: r.dense_rank, best_chunk: r.best_chunk,
    matched_terms: r.matched_terms, flags: r.flags, notices: r.notices,
  };
}

export async function createEngine({ loadJson, loadBuffer, today = () => new Date() }) {
  const [manifest, lex] = await Promise.all([loadJson('manifest.json'), loadJson('lexicon.json')]);
  initText(lex.text);
  initNegation(lex.negation);
  initGlossary(lex.glossary);
  initRegions(lex.regions);
  const S = lex.search;
  const shards = {};
  const byId = {};
  let suggestionData = null;
  async function loadSuggestions() {
    suggestionData ??= loadJson('suggestions.json').then((s) => ({ ...s, compiled: compileSpecs(s.names) }));
    return suggestionData;
  }

  function shard(name) {
    shards[name] ??= (async () => {
      const [trials, chunks, bm25, vec, scales] = await Promise.all([
        loadJson(`${name}/trials.json`), loadJson(`${name}/chunks.json`), loadJson(`${name}/bm25.json`),
        loadBuffer(`${name}/vectors.i8`), loadBuffer(`${name}/scales.f32`)]);
      return { trials, chunks, bm25, vectors: new Int8Array(vec), scales: new Float32Array(scales),
        chunkTrial: Int32Array.from(chunks, (c) => c[0]) };
    })();
    return shards[name];
  }
  const shardsFor = (statuses) => Object.entries(manifest.shards)
    .filter(([, s]) => s.statuses.some((x) => statuses.includes(x))).map(([n]) => n);

  function freshness() {
    const dates = Object.values(manifest.data_fetched_at || {}).filter(Boolean);
    if (!dates.length) return [null, true];
    const oldest = dates.sort()[0].slice(0, 10);
    const [y, m, d] = oldest.split('-').map(Number);
    const now = today();
    const days = (Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - Date.UTC(y, m - 1, d)) / 86400000;
    return [oldest, days > S.stale_days];
  }

  return {
    manifest,
    shard,

    status() {
      const [last, stale] = freshness();
      return { backend: 'browser', data_last_updated: last, data_stale: stale, data_fetched_at: manifest.data_fetched_at || {},
        trials: Object.fromEntries(Object.entries(manifest.shards || {}).map(([n, s]) => [n, s.trials])),
        regions: lex.regions.names, phases: S.phases, llm: null };
    },

    // `translate` (the search pack's Opus-MT, sentences → English): the local app's no-LLM mode; without it, no model.
    parse(body, { translate = null } = {}) {
      const text = body?.text;
      if (typeof text !== 'string' || !text.length || text.length > 20000) throw httpError(422, 'invalid text');
      if (translate) return parseTranslated(text, translate).then((r) => ({ ...r, fallback: null }));
      return { ...parseNoModel(text), fallback: null };
    },

    // `qvecs`: one MedCPT query vector per query (search pack, step 6c); without it the search is BM25 only.
    async search(body, { qvecs = null, encode = null } = {}) {
      const list = (x) => (Array.isArray(x) ? x.filter((v) => typeof v === 'string') : []);
      const conditions = list(body.conditions);
      const biomarkers = list(body.biomarkers);
      const negated = list(body.negated);
      const queries = profileQueries({ text_en: String(body.text_en ?? ''), conditions, biomarkers });
      if (!queries.length) throw httpError(400, 'nothing to search for');
      const regions = list(body.regions).filter((r) => Object.hasOwn(lex.regions.names, r));
      const phases = list(body.phases).filter((p) => S.phases.includes(p));
      const statuses = [...S.open_statuses, ...(body.include_closed ? ['closed'] : [])];
      const age = typeof body.age === 'number' && body.age >= 0 && body.age <= 120 ? body.age : null;
      const sex = ['male', 'female'].includes(body.sex) ? body.sex : null;
      const n = Number.isInteger(body.n) ? Math.min(50, Math.max(1, body.n)) : 20;
      const warn = [...new Set([...conditions, ...biomarkers, ...list(body.prior_treatments)])];
      const loaded = await Promise.all(shardsFor(statuses).map(shard));
      const vecs = qvecs ?? (encode ? await encode(queries.map((q) => q.trim()).filter(Boolean)) : null);
      const resp = search(loaded, queries, { age, sex, statuses, regions: regions.length ? regions : null,
        phases: phases.length ? phases : null }, { n, negated, warnTerms: warn.length ? warn : defaultWarnTerms(queries.slice(0, 1)),
        qvecs: vecs, rrfK: S.rrf_k, commonIdf: S.common_idf });
      const [last, stale] = freshness();
      return { results: resp.results.map(card), total_candidates: resp.total_candidates, data_last_updated: last,
        data_stale: stale, queries };
    },

    // Condition and treatment names for the fields' dropdowns (data/suggestions.json).
    async suggestions() {
      const { conditions, treatments } = await loadSuggestions();
      return { conditions, treatments };
    },

    // Greek typed into a field → English with the glossary and the official CTIS names (core/conditions.convert_field).
    async convert(body) {
      const text = typeof body?.text === 'string' ? body.text.split(/\s+/u).filter(Boolean).join(' ') : '';
      if (!text.length || text.length > 500) throw httpError(422, 'invalid text');
      if (!isGreek(text)) return { text, applied: [], changed: false, method: null };
      const [out, applied] = toEnglish(text, true, (await loadSuggestions()).compiled);
      return { text: out, applied, changed: out !== text, method: out !== text ? 'glossary' : null };
    },

    async trial(id) {
      for (const name of Object.keys(manifest.shards).sort((a, b) => (a !== 'open') - (b !== 'open'))) {
        if (!byId[name]) byId[name] = new Map((await shard(name)).trials.map((t) => [t.trial_id, t]));
        if (byId[name].has(id)) return byId[name].get(id);
      }
      throw httpError(404, 'trial not found');
    },
  };
}

// In the page: data files next to it, fetched from the same site.
export function createBrowserEngine(base = 'data/') {
  const get = async (path) => {
    const r = await fetch(base + path);
    if (!r.ok) throw httpError(r.status, `could not load ${path}`);
    return r;
  };
  return createEngine({ loadJson: async (p) => (await get(p)).json(), loadBuffer: async (p) => (await get(p)).arrayBuffer() });
}
