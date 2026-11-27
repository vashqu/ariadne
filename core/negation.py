"""Rule-based (no-LLM) negation detection for patient descriptions, English and Greek. NegEx-style.

"62yo woman, HER2-negative breast cancer, no brain metastases, no prior immunotherapy"
  → positive: "62yo woman, HER2-negative breast cancer"
  → negated:  ["brain metastases", "prior immunotherapy"]

Biomarker statuses ("HER2-negative", "αρνητικό για HIV") are facts, not negations: they are kept in the
positive text and become single tokens (her2neg) in core.text. Benchmarked against the LLM version (DESIGN §6).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import _BIOMARKER_RE, _PREFIX_RE, _TRIPLE_NEG_RE, strip_accents

# Trigger phrases (accent-free, lowercase), longest first. Each negates the words that follow it.
_PRE_TRIGGERS = sorted([
    # English
    "no", "not", "without", "denies", "denied", "negative for", "free of", "absence of", "absent", "never",
    "no history of", "no evidence of", "no signs of", "no prior", "no previous", "has not had", "has never had",
    "did not receive", "never received", "not received", "ruled out", "rules out", "neither",
    # Greek (accent-free). "μη" alone is NOT a trigger: "μη μικροκυτταρικός" = non-small cell.
    "χωρις", "οχι", "δεν εχει", "δεν εχει λαβει", "δεν ελαβε", "δεν υπαρχει", "δεν υπαρχουν", "δεν παρουσιαζει",
    "δεν εμφανιζει", "ουδεποτε", "απουσια", "ελευθερος απο", "ελευθερη απο", "αρνειται", "χωρις ιστορικο",
    "χωρις ενδειξεις", "χωρις προηγουμενη", "ποτε δεν",
], key=lambda t: -len(t.split()))
# Triggers that are themselves the negated finding: "non-smoker" → negated "smoker".
_SELF_TRIGGERS = {
    "non-smoker": "smoker", "nonsmoker": "smoker", "never smoker": "smoker", "never-smoker": "smoker",
    "μη καπνιστης": "καπνιστής", "μη καπνιστρια": "καπνίστρια", "μη-καπνιστης": "καπνιστής",
}
# Pseudo-triggers: look like negation but state a positive fact (NegEx terminology).
# "not responding to methotrexate" = methotrexate-refractory → keep it in the query.
_PSEUDO_TRIGGERS = sorted([
    "not responding", "not respond", "not responded", "no response", "not tolerate", "not tolerating",
    "not tolerated", "not controlled", "not adequately controlled", "not well controlled", "no improvement",
    "not improved", "no longer responding", "no longer", "not only", "no change", "not resolved",
    "δεν ανταποκρινεται", "δεν ανταποκριθηκε", "δεν ανταποκρινονταν", "χωρις ανταποκριση", "δεν ελεγχεται",
    "δεν ελεγχθηκε", "δεν ανεχεται", "δεν ανεχθηκε", "χωρις βελτιωση", "δεν βελτιωθηκε",
], key=lambda t: -len(t.split()))
# Words after which the scope ends.
_TERMINATORS = {"but", "however", "although", "though", "except", "yet", "with", "has", "have", "who", "which",
                "presents", "presented", "αλλα", "ομως", "ωστοσο", "εκτος", "με", "εχει", "παρουσιαζει",
                "εμφανιζει", "που", "ο", "οποιος", "οποια"}
# A scope continues through these joiners: "no diabetes or hypertension".
_JOINERS = {"or", "nor", "and", "ή", "η", "ουτε", "και"}
_MAX_SCOPE = 6

_WORD_RE = re.compile(r"[^\W_]+(?:[-+][^\W_]*)?|[.;:,!?()]", re.UNICODE)


@dataclass
class NegationResult:
    positive_text: str
    negated: list[str] = field(default_factory=list)


def _norm(word: str) -> str:
    return strip_accents(word).lower()


def _protected_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of biomarker statuses, which must not be treated as negation."""
    low = strip_accents(text).lower()
    if len(low) != len(text):  # accent stripping changed length (rare): protect nothing rather than misalign
        return []
    spans = []
    for rx in (_BIOMARKER_RE, _PREFIX_RE, _TRIPLE_NEG_RE):
        spans += [m.span() for m in rx.finditer(low)]
    return spans


def detect(text: str) -> NegationResult:
    tokens = [(m.group(0), m.start(), m.end()) for m in _WORD_RE.finditer(text)]
    norms = [_norm(t[0]) for t in tokens]
    protected = _protected_spans(text)
    is_protected = [any(s <= start < e for s, e in protected) for _, start, _ in tokens]

    removed: list[tuple[int, int]] = []
    negated: list[str] = []
    i = 0
    while i < len(tokens):
        trigger_len = 0
        if not is_protected[i]:
            for trig, finding in _SELF_TRIGGERS.items():
                parts = trig.split()
                if norms[i:i + len(parts)] == parts:
                    end = tokens[i + len(parts) - 1][2]
                    removed.append((tokens[i][1], end))
                    negated.append(finding)
                    trigger_len = -len(parts)
                    break
        if trigger_len < 0:
            i += -trigger_len
            continue
        pseudo = next((len(p.split()) for p in _PSEUDO_TRIGGERS if norms[i:i + len(p.split())] == p.split()), 0)
        if pseudo:
            i += pseudo
            continue
        if not is_protected[i]:
            for trig in _PRE_TRIGGERS:
                parts = trig.split()
                if norms[i:i + len(parts)] == parts:
                    trigger_len = len(parts)
                    break
        if not trigger_len:
            i += 1
            continue
        j = i + trigger_len
        scope_words: list[int] = []
        while j < len(tokens) and len(scope_words) < _MAX_SCOPE:
            w = norms[j]
            if not re.match(r"[^\W_]", w) or w in _TERMINATORS or is_protected[j]:
                break  # punctuation, a terminator, or a biomarker status ends the scope
            if w in _JOINERS and scope_words:
                scope_words.append(j)
                j += 1
                continue
            scope_words.append(j)
            j += 1
        while scope_words and norms[scope_words[-1]] in _JOINERS:
            scope_words.pop()
        if scope_words:
            start, end = tokens[i][1], tokens[scope_words[-1]][2]
            removed.append((start, end))
            negated.append(text[tokens[scope_words[0]][1]:end])
        i = j

    out, last = [], 0
    for s, e in removed:
        out.append(text[last:s])
        last = e
    out.append(text[last:])
    positive = re.sub(r"\s*([,;.])(\s*[,;.])+", r"\1", "".join(out))
    positive = re.sub(r"\s{2,}", " ", positive).strip(" ,;.")
    return NegationResult(positive_text=positive, negated=negated)
