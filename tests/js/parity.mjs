// Compares web/engine/ with the Python reference (pages/parity.py). Usage: node parity.mjs <site data dir> <fixture>
// Prints a JSON report: counts per check and the first mismatches. Run by tests/test_engine_parity.py.
import fs from 'node:fs';
import path from 'node:path';
import { ageSex, isGreek, regionFromText, sentences } from '../../web/engine/demographics.js';
import { createEngine } from '../../web/engine/engine.js';
import { expand, find, toEnglish } from '../../web/engine/glossary.js';
import { detect } from '../../web/engine/negation.js';
import { parseNoModel, parseTranslated, profileQueries, splitSentences } from '../../web/engine/parse.js';
import { stem, tokenize } from '../../web/engine/text.js';

const [dataDir, fixturePath] = process.argv.slice(2);
const read = (p) => fs.readFileSync(path.join(dataDir, p));
const engine = await createEngine({
  loadJson: async (p) => JSON.parse(read(p).toString('utf8')),
  loadBuffer: async (p) => { const b = read(p); return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength); },
});
const fx = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));

function equal(a, b) {
  if (typeof a === 'number' && typeof b === 'number') return a === b || Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a));
  if (Array.isArray(a)) return Array.isArray(b) && a.length === b.length && a.every((x, i) => equal(x, b[i]));
  if (a && b && typeof a === 'object' && typeof b === 'object' && !Array.isArray(b)) {
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    return [...keys].every((k) => equal(a[k], b[k]));
  }
  return a === b;
}

const report = { checks: {}, mismatches: [] };
function check(name, input, want, got) {
  report.checks[name] ??= { total: 0, failed: 0 };
  report.checks[name].total += 1;
  if (!equal(want, got)) {
    report.checks[name].failed += 1;
    if (report.mismatches.filter((m) => m.check === name).length < 5) report.mismatches.push({ check: name, input, want, got });
  }
}

for (const [w, s] of Object.entries(fx.stems)) check('stem', w, s, stem(w));
for (const [c, toks] of fx.trial_texts) check('tokenize trial text', c, toks, tokenize(c));
for (const c of fx.text_cases) {
  const t = c.text;
  check('tokenize', t, c.tokens, tokenize(t));
  check('is_greek', t, c.is_greek, isGreek(t));
  check('age_sex', t, c.age_sex, ageSex(t));
  check('region', t, c.region, regionFromText(t));
  check('sentences', t, c.sentences, sentences(t));
  check('negation', t, c.negation, detect(t));
  check('glossary', t, c.glossary, toEnglish(t));
  const parsed = parseNoModel(t);
  check('parse', t, c.parse, parsed);
  check('queries', t, c.queries, profileQueries(parsed.profile));
  const sq = t.split(/\s+/u).filter(Boolean).join(' ');
  check('translator input', t, c.mt_input, splitSentences(expand(sq, find(sq))));
  const marked = async (sentences) => sentences.map((s) => `[${s}]`);
  check('parse with translator', t, c.parse_translated, await parseTranslated(t, marked));
}
for (const c of fx.field_cases) check('field conversion', c.text, c.converted, await engine.convert({ text: c.text }));
for (const c of fx.search_cases) {
  let got;
  try { got = await engine.search(c.body); } catch (e) { got = { error: String(e) }; }
  check('search', c.body.text_en.slice(0, 80), c.response, got);
}
report.dense = [];
for (const c of fx.dense_cases) {
  const got = await engine.search(c.body, { qvecs: c.qvecs.map((v) => Float32Array.from(v)) });
  const want = c.response.results.map((r) => r.trial_id);
  const ids = got.results.map((r) => r.trial_id);
  report.dense.push({ same_position: want.filter((x, i) => ids[i] === x).length, overlap: want.filter((x) => ids.includes(x)).length,
    of: want.length });
}
console.log(JSON.stringify(report));
