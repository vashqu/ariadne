// Age, sex, region and sentences, the same as core/demographics.py and ingest/regions.py (region_from_city).
import { B, stripAccents } from './text.js';

const head = (s, n) => Array.from(s).slice(0, n).join('');
const re = (src, flags = '') => new RegExp(src, `u${flags}`);

const GREEK_LETTER = /[α-ωά-ώΑ-ΩΆ-Ώ]/gu;
const LATIN_LETTER = /[a-zA-Z]/g;

export function isGreek(text) {
  const h = head(text, 200);
  return (h.match(GREEK_LETTER) || []).length > (h.match(LATIN_LETTER) || []).length;
}

const AGE = re(`${B}(\\d+(?:\\.\\d+)?)\\s*-?\\s*(year|yr|y/o|yo|y\\.o\\.|month|week|day)s?${B}(?:[- ]old)?`, 'i');
const AGE_SEX = re(`^\\D{0,20}?${B}(\\d+)\\s*(?:yo|y/o)?\\s*([MF])${B}`);
const AGE_BARE = re(`${B}(?:i am|i'm|she is|he is|she's|he's|aged)\\s+(\\d{1,3})${B}(?!\\s*(?:%|kg|cm|lb|mg|times|[.,]\\d))`, 'i');
const FEMALE = re(`${B}(woman|female|girl|lady|she|her|mother|pregnant)${B}`, 'i');
const MALE = re(`${B}(man|male|boy|gentleman|he|his|him)${B}`, 'i');
const AGE_EL = re(`${B}(\\d+(?:[.,]\\d+)?)\\s*(ετων|ετους|χρονων|μηνων|εβδομαδων|ημερων)${B}`);
const AGE_BARE_EL = re(`${B}(?:ειμαι|ειναι|ημουν|κλεισα|εκλεισε)\\s+(\\d{1,3})${B}`
  + '(?!\\s*(?:%|κιλ|kg|cm|εκ|φορ|ωρ|λεπτ|μερ|ημερ|εβδομ|μην|mg|ml|[.,]\\d))');
const FEMALE_EL = re(`${B}(γυναικα|θηλυ|κοριτσι|κοπελα|εγκυος|η ασθενης|η μητερα μου|η γιαγια μου|η κορη μου|`
  + `η γυναικα μου|η συζυγος μου|η αδερφη μου|η αδελφη μου)${B}`);
const MALE_EL = re(`${B}(ανδρας|ανδρα|αρρεν|αγορι|ο ασθενης|αγροτης|πατερας μου|ο αντρας μου|ο γιος μου|`
  + `ο παππους μου|ο συζυγος μου|ο αδερφος μου|ο αδελφος μου)${B}`);
const SEX_ABBR_EL = re('^\\s*([αγ])\\s*,?\\s*\\d+\\s*ετων');
const FINAL_SIGMA = re(`σ${B}`, 'g');

function sexFrom(text, female, male) {
  const h = head(text, 300);
  const f = female.exec(h);
  const m = male.exec(h);
  if (f && (!m || f.index < m.index)) return 'female';
  return m ? 'male' : null;
}

export function ageSex(description) {
  if (isGreek(description)) return ageSexEl(description);
  let age = null;
  let m = AGE_SEX.exec(description);
  if (m) return [parseFloat(m[1]), m[2] === 'M' ? 'male' : 'female'];
  if ((m = AGE.exec(description))) {
    const div = { month: 12, week: 52, day: 365 }[m[2].toLowerCase()] || 1;
    age = parseFloat(m[1]) / div;
  } else if ((m = AGE_BARE.exec(description))) {
    age = parseFloat(m[1]);
  }
  return [age, sexFrom(description, FEMALE, MALE)];
}

function ageSexEl(description) {
  const low = stripAccents(description).toLowerCase().replace(FINAL_SIGMA, 'ς');
  let age = null;
  let m = AGE_EL.exec(low);
  if (m) {
    const div = { μηνων: 12, εβδομαδων: 52, ημερων: 365 }[m[2]] || 1;
    age = parseFloat(m[1].replace(',', '.')) / div;
  } else if ((m = AGE_BARE_EL.exec(low))) {
    age = parseFloat(m[1]);
  }
  if ((m = SEX_ABBR_EL.exec(low))) return [age, m[1] === 'α' ? 'male' : 'female'];
  return [age, sexFrom(low, FEMALE_EL, MALE_EL)];
}

// --- region -------------------------------------------------------------------------------------

let R;
export function initRegions(lex) {
  R = { ...lex, noise: new Set(lex.noise), greek: lex.greek_to_latin };
}

function normalizeCity(city) {
  let text = city.normalize('NFKD').replace(/\p{Mn}/gu, '').toLowerCase();
  text = Array.from(text, (c) => R.greek[c] ?? c).join('');
  return text.replace(/[^a-z]+/g, ' ').split(' ').filter((t) => t && !R.noise.has(t)).join(' ');
}

export function regionFromCity(city) {
  if (!city) return null;
  const norm = normalizeCity(city);
  if (!norm) return null;
  const tokens = norm.split(' ');
  for (const t of tokens) if (Object.hasOwn(R.region_words, t)) return R.region_words[t];
  for (const [phrase, region] of R.city_phrases) if (` ${norm} `.includes(` ${phrase} `)) return region;
  for (const t of tokens) if (Object.hasOwn(R.cities, t)) return R.cities[t];
  for (const t of tokens) for (const [prefix, region] of R.city_prefixes) if (t.startsWith(prefix)) return region;
  return null;
}

const LIVES_EL = re(`${B}(?:μενω|μενουμε|μενει|μενουν|ζω|ζουμε|ζει|κατοικω|κατοικουμε|κατοικει|ειμαι απο|`
  + `ειμαστε απο|ειναι απο)\\s+(?:(?:στη|στην|στο|στον|στα|στις|στους|σε)\\s+)?([^\\s.,;!?]+)(?:\\s+([^\\s.,;!?]+))?`, 'g');
const LIVES_EN = re(`${B}(?:live|lives|living|based|reside|resides|residing)\\s+(?:in|near)\\s+([^\\s.,;!?]+)`
  + '(?:\\s+([^\\s.,;!?]+))?', 'gi');

export function regionFromText(description) {
  const low = stripAccents(description).toLowerCase();
  for (const m of [...low.matchAll(LIVES_EL), ...low.matchAll(LIVES_EN)]) {
    const [, first, second] = m;
    let r;
    if (second && (r = regionFromCity(`${first} ${second}`)) && !regionFromCity(first)) return r;
    if ((r = regionFromCity(first))) return r;
  }
  return null;
}

export function sentences(description) {
  return description.split(/(?<=[.!?])\s+/u).filter((s) => s.split(/\s+/u).filter(Boolean).length >= 3);
}
