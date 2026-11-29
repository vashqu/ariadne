// Tokenizer, the same as core/text.py (tests/test_engine_parity.py checks every word of the index against Python).
// Python's \w, \W and \b are Unicode-aware; JavaScript's are ASCII-only even with the u flag, so the patterns below
// spell them out with W / NW / B.
import English from '../vendor/snowball/english-stemmer.js';
import Greek from '../vendor/snowball/greek-stemmer.js';

export const W = '[\\p{L}\\p{N}_]'; // Python \w
export const NW = '[^\\p{L}\\p{N}_]'; // Python \W
export const B = `(?:(?<=${W})(?!${W})|(?<!${W})(?=${W}))`; // Python \b
export const ALNUM = '[\\p{L}\\p{N}]'; // Python [^\W_]

// unicodedata.normalize("NFKD") + drop combining characters
export const stripAccents = (s) => s.normalize('NFKD').replace(/\p{Mn}/gu, '');
// str.split() + " ".join(...)
export const squash = (s) => s.split(/\s+/u).filter(Boolean).join(' ');
export const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); // valid in u-mode patterns

const POS = `positive|pos|mutant|mutated|mutations?|amplified|amplification|overexpress${W}*|rearranged|rearrangements?|fusions?|altered|alterations?|θετικ${W}*|μεταλλαξ${W}*`;
const NEG = `negative|neg|wild[- ]?type|wt|non[- ]?mutated|unmutated|αρνητικ${W}*`;
const POS_FULL = new RegExp(`^(?:${POS})$`, 'u');

let BIOMARKER_RE, PREFIX_RE, STOPWORDS, BIOMARKER_TOKENS;
export const TRIPLE_NEG_RE = new RegExp(`triple[- ]?negative|τριπλ${W}*\\s+αρνητικ${W}*`, 'gu');

export function initText(lex) {
  const marker = lex.biomarkers.join('|');
  BIOMARKER_RE = new RegExp(
    `(?<![a-z0-9α-ω])(?<markers>(?:${marker})(?:\\s*(?:/|and|και|,)\\s*(?:${marker}))*)`
    + '(?:\\s*(?:status|expression|receptor|ihc))?\\s*[-:(\\s]*\\s*'
    + `(?<pol>${POS}|${NEG}|low|\\+{1,3}|-(?![a-z0-9α-ω]))(?:\\s*\\))?(?![a-z0-9α-ω])`, 'gu');
  PREFIX_RE = new RegExp(
    `(?<![a-z0-9α-ω])(?<pol>mutat${W}*|μεταλλαξ${W}*|positive|negative|θετικ${W}*|αρνητικ${W}*)`
    + `\\s+(?:in|of|for|στο|στον|στη|στην|του|της|για|σε)?\\s*(?<marker>${marker})(?![a-z0-9α-ω])`, 'gu');
  STOPWORDS = new Set(lex.stopwords);
  BIOMARKER_TOKENS = new Set(['triplenegative']);
  for (const m of lex.biomarkers) for (const p of ['pos', 'neg', 'low']) BIOMARKER_TOKENS.add(m + p);
}

export const biomarkerRegexes = () => [BIOMARKER_RE, PREFIX_RE, TRIPLE_NEG_RE];
export const isBiomarkerToken = (t) => BIOMARKER_TOKENS.has(t);

function polarity(pol) {
  if (pol.startsWith('+') || POS_FULL.test(pol) || pol.startsWith('mutat')) return 'pos';
  if (pol === 'low') return 'low';
  return 'neg';
}

export function normalize(text) {
  text = stripAccents(text).toLowerCase();
  text = text.replaceAll('−', '-').replaceAll('–', '-').replaceAll('＋', '+').replaceAll('ς', 'σ');
  text = text.replace(/pd[- ]?l1/gu, 'pdl1');
  text = text.replace(/brca\s*1\s*\/\s*2/gu, 'brca1/brca2');
  text = text.replace(TRIPLE_NEG_RE, ' triplenegative ');
  text = text.replace(BIOMARKER_RE, (...args) => {
    const g = args.at(-1);
    const pol = polarity(g.pol);
    return ` ${g.markers.split(/\s*(?:\/|and|και|,)\s*/u).filter(Boolean).map((mk) => mk + pol).join(' ')} `;
  });
  return text.replace(PREFIX_RE, (...args) => {
    const g = args.at(-1);
    return ` ${g.marker}${polarity(g.pol)} `;
  });
}

const en = new English();
const el = new Greek();
const stemCache = new Map();

export function stem(token) {
  let s = stemCache.get(token);
  if (s !== undefined) return s;
  if (BIOMARKER_TOKENS.has(token) || /^[0-9]+$/.test(token)) s = token;
  else if (/[α-ω]/u.test(token)) s = el.stemWord(token);
  else s = en.stemWord(token);
  if (stemCache.size > 200000) stemCache.clear();
  stemCache.set(token, s);
  return s;
}

export function tokenize(text, keepStopwords = false) {
  if (!text) return [];
  const raw = normalize(text).match(/[a-z0-9α-ω]+/gu) || [];
  return raw.filter((t) => keepStopwords || !STOPWORDS.has(t)).map(stem);
}

export function containsPhrase(hay, needle) {
  const n = needle.length;
  if (n === 0 || n > hay.length) return false;
  outer: for (let i = 0; i <= hay.length - n; i++) {
    for (let j = 0; j < n; j++) if (hay[i + j] !== needle[j]) continue outer;
    return true;
  }
  return false;
}
