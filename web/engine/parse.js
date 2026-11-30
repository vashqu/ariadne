// The static site's parsers, the same as core/parse.py: without any model (parse_no_model) and with the search pack's
// translator (parse with use_llm=False, the local app's no-LLM mode), plus profile_queries.
import { ageSex, isGreek, regionFromText, sentences } from './demographics.js';
import { expand, find, toEnglish } from './glossary.js';
import { detect } from './negation.js';
import { squash } from './text.js';

export function parseNoModel(text) {
  text = squash(text);
  const greek = isGreek(text);
  let [age, sex] = ageSex(text);
  if (age !== null && !(age >= 0 && age <= 120)) age = null;
  const region = regionFromText(text);
  const sources = {};
  if (age !== null) sources.age = 'regex';
  if (sex !== null) sources.sex = 'regex';
  if (region !== null) sources.region = 'dictionary';
  let textEn = text;
  let applied = [];
  if (greek) {
    [textEn, applied] = toEnglish(text);
    sources.text_en = 'glossary';
  }
  const { negated } = detect(textEn);
  if (negated.length) sources.negated = 'rule';
  const profile = { text_en: textEn, age, sex, region, conditions: [], biomarkers: [], stage: null, ecog: null,
    prior_treatments: [], prior_lines: null, negated };
  return { profile, mode: 'no-model', language: greek ? 'el' : 'en', glossary: applied, sources };
}

const MAX_WORDS = 40; // core/translate.py _MAX_WORDS: Marian drops the tail of long inputs
const words = (s) => s.split(' ').filter(Boolean).length; // the text is squashed: single spaces only

// core/translate.split_sentences: what the translator gets, one sentence (or a few list items) at a time.
export function splitSentences(text) {
  const out = [];
  for (const s of text.trim().split(/(?<=[.;!?\u00b7])\s+/u)) {
    if (words(s) <= MAX_WORDS) { out.push(s); continue; }
    let part = [];
    for (const piece of s.split(/(?<=,)\s+/u)) { // long lists: translate a few items at a time
      if (part.length && words([...part, piece].join(' ')) > MAX_WORDS) { out.push(part.join(' ')); part = []; }
      part.push(piece);
    }
    if (part.length) out.push(part.join(' '));
  }
  return out.filter(Boolean);
}

// With the search pack: Greek abbreviations written out in Greek, then translated sentence by sentence
// (`translate`: sentences → English sentences, the pack's Opus-MT), as core/parse.parse(use_llm=False).
export async function parseTranslated(text, translate) {
  text = squash(text);
  const greek = isGreek(text);
  let [age, sex] = ageSex(text);
  if (age !== null && !(age >= 0 && age <= 120)) age = null; // as parse_no_model; the profile can't hold it
  const region = regionFromText(text);
  const sources = {};
  if (age !== null) sources.age = 'regex';
  if (sex !== null) sources.sex = 'regex';
  if (region !== null) sources.region = 'dictionary';
  const hits = greek ? find(text) : [];
  let textEn = text;
  if (greek) {
    const parts = splitSentences(expand(text, hits));
    textEn = parts.length ? (await translate(parts)).join(' ') : '';
    sources.text_en = 'opus-mt';
  }
  const { negated } = detect(textEn);
  if (negated.length) sources.negated = 'rule';
  const applied = [...new Set(hits.filter((h) => h.reading).map((h) => `${h.abbr} → ${h.reading.greek}`))].sort();
  const profile = { text_en: textEn, age, sex, region, conditions: [], biomarkers: [], stage: null, ecog: null,
    prior_treatments: [], prior_lines: null, negated };
  return { profile, mode: 'no-llm', language: greek ? 'el' : 'en', glossary: applied, sources };
}

export function profileQueries(profile) {
  const main = detect(profile.text_en).positive_text; // negation "rule"
  const out = [main, ...sentences(main), ...profile.conditions, ...profile.biomarkers];
  const seen = new Set();
  const uniq = [];
  for (const q of out) {
    if (q.trim() && !seen.has(q.toLowerCase())) { seen.add(q.toLowerCase()); uniq.push(q); }
  }
  return uniq;
}
