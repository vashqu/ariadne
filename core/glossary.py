"""Greek medical abbreviations (core/glossary_el.md): found in a description before translation (DESIGN §4).

- Qwen mode: `hints()` lists what each abbreviation means; ambiguous ones list every reading.
- Opus-MT mode: `expand()` replaces each resolved abbreviation with its Greek expansion; ambiguous ones stay.
- No model (static site): `to_english()` replaces resolved abbreviations and the written-out Greek terms with English.

Abbreviations match as whole words, case-sensitive (so lowercase words never match). Latin letters that look Greek
are read as Greek inside all-caps tokens of a Greek text ("AY" typed with a Latin A and Y is ΑΥ).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .demographics import is_greek
from .text import strip_accents

GLOSSARY_PATH = Path(__file__).resolve().parent / "glossary_el.md"
_LOOKALIKE = str.maketrans("ABEHIKMNOPTXYZ", "ΑΒΕΗΙΚΜΝΟΡΤΧΥΖ")
_CAPS_TOKEN = re.compile(r"(?<!\w)[A-ZΑ-Ω][A-ZΑ-Ω]+(?!\w)")


@dataclass(frozen=True)
class Entry:
    abbr: str
    greek: str
    english: str
    rule: str = ""  # "", "ambiguous" or "before number"


@dataclass
class Hit:
    abbr: str
    start: int
    end: int
    reading: Entry | None  # None: ambiguous here
    options: list[Entry] = field(default_factory=list)


@lru_cache(maxsize=4)
def load(path: Path = GLOSSARY_PATH) -> dict[str, list[Entry]]:
    """Reviewed rows only: `| Abbr | Greek | English | Rule | Reviewed |`."""
    out: dict[str, list[Entry]] = {}
    for line in path.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or cells[0] in ("Abbr", "") or set(cells[0]) <= {"-"}:
            continue
        abbr, greek, english, rule, reviewed = cells
        if reviewed.lower() == "yes":
            out.setdefault(abbr, []).append(Entry(abbr, greek, english, rule.lower()))
    return out


@lru_cache(maxsize=4)
def _pattern(path: Path = GLOSSARY_PATH) -> re.Pattern:
    keys = sorted(load(path), key=len, reverse=True)  # longest first: ΥΔ-ΠΣ before ΥΔ, ΣΔ2 before ΣΔ
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in keys) + r")(?!\w)")


def _lookalikes_to_greek(text: str) -> str:
    """Same length as `text`, so match offsets stay valid."""
    if not is_greek(text):
        return text
    return _CAPS_TOKEN.sub(lambda m: m.group(0).translate(_LOOKALIKE)
                           if re.fullmatch(r"[ABEHIKMNOPTXYZΑ-Ω]+", m.group(0)) else m.group(0), text)


def _resolve(entries: list[Entry], text: str, end: int) -> Entry | None:
    before_number = [e for e in entries if e.rule == "before number"]
    if before_number and re.match(r"\s*:?\s*\d", text[end:]):
        return before_number[0]
    rest = [e for e in entries if e.rule != "before number"]
    return rest[0] if len(rest) == 1 else None


def find(text: str, path: Path = GLOSSARY_PATH) -> list[Hit]:
    entries = load(path)
    if not entries:
        return []
    scan = _lookalikes_to_greek(text)
    hits = []
    for m in _pattern(path).finditer(scan):
        options = entries[m.group(1)]
        hits.append(Hit(m.group(1), m.start(), m.end(), _resolve(options, scan, m.end()), options))
    return hits


def expand(text: str, hits: list[Hit]) -> str:
    """Replace resolved abbreviations with their Greek expansion (for Opus-MT)."""
    out, pos = [], 0
    for h in hits:
        if h.reading:
            out += [text[pos:h.start], h.reading.greek]
            pos = h.end
    return "".join(out) + text[pos:]


# --- no model (static site, DESIGN §10 step 6): Greek → English with the glossary alone -------------------

FUNCTION_WORDS = ("του", "της", "των", "τον", "το", "τη", "την", "τα", "και", "στο", "στη", "στην", "στον", "στα")
_FUNCTION_RE = "(?:" + "|".join(FUNCTION_WORDS) + ")"


def term_specs(path: Path = GLOSSARY_PATH) -> list[tuple[list[tuple[str, bool]], str]]:
    """Every written-out Greek term of the glossary → its English reading, longest first: [([(stem, any_ending)],
    english)]. Words longer than 4 letters keep all but their last 3 letters (at least 3) and match any ending, so
    `καρδιακής ανεπάρκειας` matches `καρδιακή ανεπάρκεια`. Written-out terms are unambiguous even where the
    abbreviation is not. The browser builds the same patterns from this list (pages/build.py exports it)."""
    seen, out = set(), []
    for entries in load(path).values():
        for e in entries:
            words = [w for w in re.findall(r"\w+", e.greek) if not re.fullmatch(_FUNCTION_RE, w)]
            key = tuple(strip_accents(w.lower()) for w in words)
            if not words or not e.english or key in seen:
                continue
            seen.add(key)
            spec = []
            for w in key:
                if len(w) > 4 and re.fullmatch(r"[α-ως]+", w):
                    spec.append((w[:max(3, len(w) - 3)], True))
                else:
                    spec.append((w, False))
            out.append((len(" ".join(key)), spec, e.english))
    return [(spec, en) for _, spec, en in sorted(out, key=lambda x: -x[0])]


@lru_cache(maxsize=4)
def _term_patterns(path: Path = GLOSSARY_PATH) -> list[tuple[re.Pattern, str]]:
    sep = rf"\W+(?:{_FUNCTION_RE}\W+)?"
    out = []
    for spec, english in term_specs(path):
        parts = ["".join("[σς]" if c in "σς" else c for c in re.escape(stem)) + (r"\w*" if any_end else "")
                 for stem, any_end in spec]
        out.append((re.compile(r"(?<!\w)" + sep.join(parts) + r"(?!\w)"), english))
    return out


def to_english(text: str, written_terms: bool = True, path: Path = GLOSSARY_PATH) -> tuple[str, list[str]]:
    """No-model Greek → mixed text for the English index: resolved abbreviations, then (optionally) the glossary's
    written-out terms in any grammatical form, replaced by English. Returns (text, what was replaced)."""
    text = " ".join(text.split())
    applied: list[str] = []
    out, pos = [], 0
    for h in find(text, path):
        if h.reading:
            out += [text[pos:h.start], h.reading.english]
            pos = h.end
            applied.append(f"{h.abbr} → {h.reading.english}")
    text = "".join(out) + text[pos:]
    if written_terms:
        low = strip_accents(text).lower()
        if len(low) != len(text):  # can't map positions back (rare): work on the normalized text
            text = low
        spans: list[tuple[int, int, str]] = []
        for pat, english in _term_patterns(path):
            for m in pat.finditer(low):
                if not any(m.start() < e and s < m.end() for s, e, _ in spans):
                    spans.append((m.start(), m.end(), english))
                    applied.append(f"{text[m.start():m.end()]} → {english}")
        out, pos = [], 0
        for s, e, english in sorted(spans):
            out += [text[pos:s], english]
            pos = e
        text = "".join(out) + text[pos:]
    return text, list(dict.fromkeys(applied))


def hints(hits: list[Hit]) -> list[str]:
    """One line per abbreviation found, for the Qwen prompt."""
    seen, lines = set(), []
    for h in hits:
        key = (h.abbr, h.reading)
        if key in seen:
            continue
        seen.add(key)
        if h.reading:
            lines.append(f"{h.abbr} = {h.reading.greek} = {h.reading.english}")
        else:
            opts = [e for e in h.options if e.rule != "before number"]
            lines.append(f"{h.abbr} = " + " or ".join(f"{e.greek} ({e.english})" for e in opts)
                         + ": choose from context")
    return lines
