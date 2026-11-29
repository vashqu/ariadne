// Hybrid search, the same as core/bm25.py + core/search.py: hard filters → BM25 (+ MedCPT vectors when the search
// pack gives query vectors) per query → Reciprocal Rank Fusion, with matched terms, flags and neutral notices.
import { ALNUM, containsPhrase, isBiomarkerToken, tokenize } from './text.js';

const f32 = Math.fround;
const K1 = 1.2;
const B = 0.75;

// BM25 over several shards as one corpus. numpy computes the scores in float32; every step is rounded the same way
// here (Math.fround) so that scores, and therefore rankings and ties, are identical to Python.
export class BM25Shards {
  constructor(bm25s) {
    this.shards = bm25s;
    this.dl = bm25s.map((s) => Float32Array.from(s.dl));
    this.nDocs = this.dl.reduce((a, d) => a + d.length, 0);
    let total = 0;
    for (const d of this.dl) for (const x of d) total += x; // integer lengths: exact, as numpy's float32 sum here
    this.avgdl = this.nDocs ? total / this.nDocs : 1.0;
  }

  idf(term) {
    let df = 0;
    for (const s of this.shards) df += Math.floor((s.t[term]?.length ?? 0) / 2);
    if (df === 0) return 0.0;
    return Math.log(1 + (this.nDocs - df + 0.5) / (df + 0.5));
  }

  scores(queryTokens) {
    const out = this.dl.map((d) => new Float32Array(d.length));
    const avg = f32(this.avgdl);
    const k1 = f32(K1);
    const k1p1 = f32(K1 + 1);
    for (const term of new Set(queryTokens)) {
      const idf = this.idf(term);
      if (idf === 0.0) continue;
      const idf32 = f32(idf);
      this.shards.forEach((shard, s) => {
        const post = shard.t[term];
        if (!post) return;
        const dl = this.dl[s];
        const o = out[s];
        for (let i = 0; i < post.length; i += 2) {
          const d = post[i];
          const tf = f32(post[i + 1]);
          // K1 * (1 - B + B * dl / avgdl), evaluated left to right as Python does
          const norm = f32(k1 * f32(0.25 + f32(f32(B * dl[d]) / avg)));
          o[d] = f32(o[d] + f32(f32(f32(idf32 * tf) * k1p1) / f32(tf + norm)));
        }
      });
    }
    return out;
  }
}

// --- filters (fail-open: missing data never removes a trial, it adds a flag) --------------------------

const get = (t, k, d) => (Object.hasOwn(t, k) ? t[k] : d);

export function checkFilters(t, f) {
  const flags = [];
  if (!f.statuses.includes(t.status_tag)) return [false, flags];
  if (t.status_conflict) flags.push('status_conflict');
  const lo = t.min_age_years ?? null;
  const hi = t.max_age_years ?? null;
  if (f.age !== null && f.age !== undefined) {
    if (lo !== null && f.age < lo) return [false, flags];
    if (hi !== null && f.age > hi) return [false, flags];
  }
  if (lo === null && hi === null) flags.push('age_unspecified');
  if (t.age_is_approximate) flags.push('age_approximate');
  if (f.sex && !['all', f.sex].includes(get(t, 'sex', 'all'))) return [false, flags];
  if (f.regions?.length) {
    const site = new Set();
    for (const s of get(t, 'sites_gr', [])) for (const r of (s.regions?.length ? s.regions : ['unknown'])) site.add(r);
    if (!site.size) flags.push('region_unknown');
    else if (!f.regions.some((r) => site.has(r))) {
      if (site.has('unknown')) flags.push('region_unknown');
      else return [false, flags];
    }
  }
  const phases = get(t, 'phase', []);
  if (f.phases?.length) {
    if (t.study_type === 'OBSERVATIONAL' || (phases?.length === 1 && phases[0] === 'na')) return [false, flags];
    if (!phases?.length) flags.push('phase_unspecified');
    else if (!phases.some((p) => f.phases.includes(p))) return [false, flags];
  }
  if (f.healthy_volunteer) {
    const hv = t.healthy_volunteers;
    if (hv === false) return [false, flags];
    if (hv === null || hv === undefined) flags.push('healthy_volunteers_unspecified');
  }
  return [true, flags];
}

// --- explanations -----------------------------------------------------------------------------------

const WORD = new RegExp(`${ALNUM}+(?:[-+/]${ALNUM}+)*[-+]?`, 'gu');
const words = (s) => s.match(WORD) || [];
const subset = (a, b) => [...a].every((x) => b.has(x));

export function matchedTerms(queries, docTokens, common) {
  const seen = new Set();
  const out = [];
  for (const q of queries) {
    for (const word of words(q)) {
      const toks = tokenize(word);
      if (Array.from(word).length < 2 || !toks.length || (common && toks.every(common))) continue;
      const low = word.toLowerCase();
      if (toks.every((t) => docTokens.has(t)) && !seen.has(low)) { seen.add(low); out.push(word); }
    }
  }
  return out;
}

export function defaultWarnTerms(queries) {
  const terms = [];
  for (const q of queries) for (const p of q.split(/[,;.\n]/u)) if (p.trim()) terms.push(p.trim());
  return [...new Set(terms)];
}

export function notices(t, warnTerms, negated) {
  const out = [];
  const negTokens = negated.map((x) => new Set(tokenize(x)));
  const exclusion = [...(t.exclusion_en || []), ...(t.exclusion_el || [])].map((c) => [c, tokenize(c)]);
  const inclusion = [...(t.inclusion_en || []), ...(t.inclusion_el || [])].map((c) => [c, tokenize(c)]);
  const own = new Set(tokenize([t.brief_title_en || '', t.title_en || '', ...(t.conditions_en || [])].join(' ')));
  const candidates = [];
  for (const term of warnTerms) {
    const toks = tokenize(term);
    candidates.push([term, toks]);
    if (toks.length > 1) {
      for (const word of words(term)) for (const tok of tokenize(word)) if (isBiomarkerToken(tok)) candidates.push([word, [tok]]);
    }
  }
  for (const [term, toks] of candidates) {
    const set = new Set(toks);
    if (!toks.length || negTokens.some((neg) => subset(set, neg)) || subset(set, own)) continue;
    for (const [crit, ctoks] of exclusion) {
      if (containsPhrase(ctoks, toks)) { out.push({ kind: 'exclusion_mention', term, criterion: crit }); break; }
    }
  }
  negated.forEach((term) => {
    const toks = tokenize(term);
    for (const [crit, ctoks] of inclusion) {
      if (toks.length && containsPhrase(ctoks, toks)) { out.push({ kind: 'inclusion_mentions_negated', term, criterion: crit }); break; }
    }
  });
  return out;
}

// --- search -----------------------------------------------------------------------------------------

function docTokens(shard, ti) {
  if (!shard.docTerms) { // the trial's indexed words = its BM25 postings, inverted once per shard
    shard.docTerms = Array.from({ length: shard.trials.length }, () => new Set());
    for (const [term, post] of Object.entries(shard.bm25.t)) for (let i = 0; i < post.length; i += 2) shard.docTerms[post[i]].add(term);
  }
  return shard.docTerms[ti];
}

function chunkScores(shard, q) {
  const dim = q.length;
  const n = shard.scales.length;
  const out = new Float32Array(n);
  for (let c = 0; c < n; c++) {
    let s = 0;
    const off = c * dim;
    for (let i = 0; i < dim; i++) s += q[i] * shard.vectors[off + i];
    out[c] = f32(f32(s) * shard.scales[c]);
  }
  return out;
}

// Python round(x, 5): exact ties go to the even digit (toFixed rounds them up). A double is an exact tie at 5
// decimals only when it is an odd multiple of 1/64 (e.g. 1/64 = 0.015625 → 0.01562).
function round5(x) {
  const t = x * 64;
  if (Number.isInteger(t) && t % 2 !== 0) {
    const n = Math.floor(x * 1e5);
    return (n % 2 === 0 ? n : n + 1) / 1e5;
  }
  return Number(x.toFixed(5));
}

export function search(shards, queries, filters, { k = 100, n = 20, negated = [], warnTerms = null, qvecs = null,
  rrfK = 60, commonIdf = 1.2 } = {}) {
  queries = queries.map((q) => q.trim()).filter(Boolean);
  const candMask = [];
  const flags = new Map();
  let total = 0;
  shards.forEach((sh, si) => {
    const mask = new Uint8Array(sh.trials.length);
    sh.trials.forEach((t, ti) => {
      const [ok, fl] = checkFilters(t, filters);
      if (ok) { mask[ti] = 1; flags.set(`${si}:${ti}`, fl); total += 1; }
    });
    candMask.push(mask);
  });

  const fused = new Map();
  const bestBm25 = new Map();
  const bestDense = new Map();
  const bestChunk = new Map();
  const addRanking = (ranked, best) => {
    ranked.slice(0, k).forEach((key, i) => {
      const rank = i + 1;
      fused.set(key, (fused.get(key) ?? 0.0) + 1.0 / (rrfK + rank));
      best.set(key, Math.min(best.get(key) ?? rank, rank));
    });
  };

  const bm = new BM25Shards(shards.map((sh) => sh.bm25));
  if (queries.length) {
    for (const q of queries) {
      const perShard = bm.scores(tokenize(q));
      const scored = [];
      perShard.forEach((s, si) => {
        for (let ti = 0; ti < s.length; ti++) if (s[ti] > 0 && candMask[si][ti]) scored.push([s[ti], `${si}:${ti}`]);
      });
      scored.sort((a, b) => b[0] - a[0]);
      addRanking(scored.map((x) => x[1]), bestBm25);
    }
  }

  if (qvecs && queries.length) {
    qvecs.forEach((q) => {
      const scored = [];
      shards.forEach((sh, si) => {
        const cs = chunkScores(sh, q);
        const trialBest = new Float32Array(sh.trials.length).fill(-Infinity);
        for (let c = 0; c < cs.length; c++) if (cs[c] > trialBest[sh.chunkTrial[c]]) trialBest[sh.chunkTrial[c]] = cs[c];
        for (let ti = 0; ti < sh.trials.length; ti++) if (candMask[si][ti]) scored.push([trialBest[ti], `${si}:${ti}`]);
        const order = Array.from(cs.keys()).sort((a, b) => cs[b] - cs[a]).slice(0, k * 3);
        for (const c of order) {
          const key = `${si}:${sh.chunkTrial[c]}`;
          const prev = bestChunk.get(key);
          if (!prev || cs[c] > prev[0]) bestChunk.set(key, [cs[c], sh.chunks[c][1]]);
        }
      });
      scored.sort((a, b) => b[0] - a[0]);
      addRanking(scored.map((x) => x[1]), bestDense);
    });
  }

  const top = [...fused.entries()].sort((a, b) => b[1] - a[1]).slice(0, n);
  const common = (tok) => bm.idf(tok) < commonIdf;
  const warn = warnTerms ?? defaultWarnTerms(queries);
  const results = top.map(([key, score]) => {
    const [si, ti] = key.split(':').map(Number);
    const t = shards[si].trials[ti];
    return {
      trial: t, score: round5(score), bm25_rank: bestBm25.get(key) ?? null, dense_rank: bestDense.get(key) ?? null,
      best_chunk: bestChunk.get(key)?.[1] ?? null, matched_terms: matchedTerms(queries, docTokens(shards[si], ti), common),
      flags: flags.get(key), notices: notices(t, warn, negated),
    };
  });
  return { results, total_candidates: total };
}
