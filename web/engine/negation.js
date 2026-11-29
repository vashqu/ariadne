// Rule-based negation, the same as core/negation.py. Trigger lists come from data/lexicon.json (exported from Python).
import { ALNUM, biomarkerRegexes, stripAccents } from './text.js';

let PRE, SELF, PSEUDO, TERMINATORS, JOINERS, MAX_SCOPE;
const WORD_RE = new RegExp(`${ALNUM}+(?:[-+]${ALNUM}*)?|[.;:,!?()]`, 'gu');
const STARTS_ALNUM = new RegExp(`^${ALNUM}`, 'u');

export function initNegation(lex) {
  PRE = lex.pre_triggers.map((t) => t.split(' '));
  SELF = Object.entries(lex.self_triggers).map(([t, f]) => [t.split(' '), f]);
  PSEUDO = lex.pseudo_triggers.map((t) => t.split(' '));
  TERMINATORS = new Set(lex.terminators);
  JOINERS = new Set(lex.joiners);
  MAX_SCOPE = lex.max_scope;
}

const norm = (w) => stripAccents(w).toLowerCase();
const startsWith = (norms, i, parts) => parts.every((p, k) => norms[i + k] === p);

function protectedSpans(text) {
  const low = stripAccents(text).toLowerCase();
  if (low.length !== text.length) return []; // accent stripping changed the length: protect nothing
  const spans = [];
  for (const rx of biomarkerRegexes()) for (const m of low.matchAll(rx)) spans.push([m.index, m.index + m[0].length]);
  return spans;
}

export function detect(text) {
  const tokens = [...text.matchAll(WORD_RE)].map((m) => [m[0], m.index, m.index + m[0].length]);
  const norms = tokens.map((t) => norm(t[0]));
  const spans = protectedSpans(text);
  const isProtected = tokens.map(([, start]) => spans.some(([s, e]) => s <= start && start < e));
  const removed = [];
  const negated = [];
  let i = 0;
  while (i < tokens.length) {
    let triggerLen = 0;
    if (!isProtected[i]) {
      for (const [parts, finding] of SELF) {
        if (startsWith(norms, i, parts)) {
          removed.push([tokens[i][1], tokens[i + parts.length - 1][2]]);
          negated.push(finding);
          triggerLen = -parts.length;
          break;
        }
      }
    }
    if (triggerLen < 0) { i += -triggerLen; continue; }
    const pseudo = PSEUDO.find((parts) => startsWith(norms, i, parts));
    if (pseudo) { i += pseudo.length; continue; }
    if (!isProtected[i]) {
      for (const parts of PRE) if (startsWith(norms, i, parts)) { triggerLen = parts.length; break; }
    }
    if (!triggerLen) { i += 1; continue; }
    let j = i + triggerLen;
    const scope = [];
    while (j < tokens.length && scope.length < MAX_SCOPE) {
      const w = norms[j];
      if (!STARTS_ALNUM.test(w) || TERMINATORS.has(w) || isProtected[j]) break;
      scope.push(j);
      j += 1;
    }
    while (scope.length && JOINERS.has(norms[scope.at(-1)])) scope.pop();
    if (scope.length) {
      const end = tokens[scope.at(-1)][2];
      removed.push([tokens[i][1], end]);
      negated.push(text.slice(tokens[scope[0]][1], end));
    }
    i = j;
  }
  const out = [];
  let last = 0;
  for (const [s, e] of removed) { out.push(text.slice(last, s)); last = e; }
  out.push(text.slice(last));
  let positive = out.join('').replace(/\s*([,;.])(\s*[,;.])+/gu, '$1');
  positive = positive.replace(/\s{2,}/gu, ' ').replace(/^[ ,;.]+|[ ,;.]+$/gu, '');
  return { positive_text: positive, negated };
}
