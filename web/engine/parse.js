// The static site's parser without any model, the same as core/parse.py (parse_no_model, profile_queries).
import { ageSex, isGreek, regionFromText, sentences } from './demographics.js';
import { toEnglish } from './glossary.js';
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
