// Greek medical glossary, the same as core/glossary.py (find + to_english). Entries come from data/lexicon.json.
import { isGreek } from './demographics.js';
import { NW, W, escapeRe, squash, stripAccents } from './text.js';

let G, ABBR_RE, TERMS, SEP;
const LOOKALIKE = Object.fromEntries([...'ABEHIKMNOPTXYZ'].map((c, i) => [c, 'ΑΒΕΗΙΚΜΝΟΡΤΧΥΖ'[i]]));
const CAPS_TOKEN = new RegExp(`(?<!${W})[A-ZΑ-Ω][A-ZΑ-Ω]+(?!${W})`, 'gu');
const LOOKALIKE_ONLY = /^[ABEHIKMNOPTXYZΑ-Ω]+$/u;

export function initGlossary(lex) {
  G = {};
  for (const [abbr, list] of Object.entries(lex.entries)) {
    G[abbr] = list.map(([greek, english, rule]) => ({ abbr, greek, english, rule }));
  }
  ABBR_RE = lex.order.length ? new RegExp(`(?<!${W})(${lex.order.map(escapeRe).join('|')})(?!${W})`, 'gu') : null;
  SEP = `${NW}+(?:(?:${lex.function_words.join('|')})${NW}+)?`;
  TERMS = compileSpecs(lex.terms);
}

// [[[stem, anyEnding], ...], english] lists (core/glossary.make_specs) → patterns, as compile_specs in Python.
export function compileSpecs(specs) {
  return specs.map(([spec, english]) => {
    const parts = spec.map(([stem, anyEnd]) => Array.from(escapeRe(stem), (c) => ('σς'.includes(c) ? '[σς]' : c)).join('')
      + (anyEnd ? `${W}*` : ''));
    return [new RegExp(`(?<!${W})${parts.join(SEP)}(?!${W})`, 'gu'), english, spec.map(([stem]) => stem).join(' ').length];
  });
}

function lookalikesToGreek(text) {
  if (!isGreek(text)) return text;
  return text.replace(CAPS_TOKEN, (m) => (LOOKALIKE_ONLY.test(m) ? Array.from(m, (c) => LOOKALIKE[c] ?? c).join('') : m));
}

function resolve(options, text, end) {
  const beforeNumber = options.filter((e) => e.rule === 'before number');
  if (beforeNumber.length && /^\s*:?\s*\d/u.test(text.slice(end))) return beforeNumber[0];
  const rest = options.filter((e) => e.rule !== 'before number');
  return rest.length === 1 ? rest[0] : null;
}

export function find(text) {
  if (!ABBR_RE) return [];
  const scan = lookalikesToGreek(text);
  return [...scan.matchAll(ABBR_RE)].map((m) => {
    const end = m.index + m[0].length;
    return { abbr: m[1], start: m.index, end, reading: resolve(G[m[1]], scan, end), options: G[m[1]] };
  });
}

// Resolved abbreviations written out in Greek (for the translator), as glossary.expand in Python.
export function expand(text, hits) {
  const out = [];
  let pos = 0;
  for (const h of hits) {
    if (h.reading) { out.push(text.slice(pos, h.start), h.reading.greek); pos = h.end; }
  }
  return out.join('') + text.slice(pos);
}

// `names`: extra compiled terms (the official CTIS condition names), after the glossary's own.
export function toEnglish(text, writtenTerms = true, names = null) {
  text = squash(text);
  const applied = [];
  let out = [];
  let pos = 0;
  for (const h of find(text)) {
    if (h.reading) {
      out.push(text.slice(pos, h.start), h.reading.english);
      pos = h.end;
      applied.push(`${h.abbr} → ${h.reading.english}`);
    }
  }
  text = out.join('') + text.slice(pos);
  if (writtenTerms) {
    const low = stripAccents(text).toLowerCase();
    if (low.length !== text.length) text = low;
    const spans = [];
    // with names, all terms longest first (stable sort: the glossary wins ties), as in Python
    const patterns = names ? [...TERMS, ...names].sort((a, b) => b[2] - a[2]) : TERMS;
    for (const [rx, english] of patterns) {
      for (const m of low.matchAll(rx)) {
        const s = m.index;
        const e = s + m[0].length;
        if (!spans.some(([a, b]) => s < b && a < e)) {
          spans.push([s, e, english]);
          applied.push(`${text.slice(s, e)} → ${english}`);
        }
      }
    }
    spans.sort((a, b) => a[0] - b[0]);
    out = [];
    pos = 0;
    for (const [s, e, english] of spans) { out.push(text.slice(pos, s), english); pos = e; }
    text = out.join('') + text.slice(pos);
  }
  return [text, [...new Set(applied)]];
}
