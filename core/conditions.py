"""Condition names from the trials themselves (DESIGN §7): suggestions for the Conditions field, and the official
Greek ↔ English names of CTIS trials, whose Greek and English condition lists are parallel."""

from __future__ import annotations

import re
from collections import Counter

from .text import strip_accents

_GREEK = re.compile(r"[α-ωά-ώΑ-ΩΆ-Ώ]")


def _clean(name: str) -> str:
    return " ".join(re.sub(r"\(.*?\)", " ", name).split())  # "(ΜΜΚΠ)", "(NSCLC)": abbreviations in brackets


def greek_english_pairs(trials) -> list[tuple[str, str]]:
    """[(Greek name, English name)] from CTIS trials whose two condition lists have the same length. A Greek name
    with several English names keeps the most frequent (ties: alphabetical), so the result is deterministic."""
    counts: Counter = Counter()
    for t in trials:
        el, en = t.get("conditions_el") or [], t.get("conditions_en") or []
        if el and len(el) == len(en):
            for g, e in zip(el, en):
                g, e = _clean(g), " ".join(e.split())
                if g and e and _GREEK.search(g):
                    counts[(g, e)] += 1
    best: dict[str, tuple[int, str, str]] = {}
    for (g, e), n in counts.items():
        key = strip_accents(g).lower()
        cand = (-n, e.lower(), g)
        if key not in best or cand < best[key][:3]:
            best[key] = (*cand, e)
    return sorted((g, e) for _, _, g, e in best.values())


# --- suggestions for the Conditions and Prior treatments fields ---------------------------------------------

_TYPE_PREFIX = re.compile(r"^(?P<type>[A-Za-z_ ]{3,30}):\s*")
_SKIP_TYPES = {"behavioral", "diagnostic_test", "diagnostic test"}
_DOSE = re.compile(r"\s+\d[\d.,]*\s*(?:mg|µg|μg|mcg|g|ml|iu|units?|%|mg/ml)\b.*$", re.I)


def _treatment(name: str) -> str | None:
    """"Drug: Pembrolizumab" → "Pembrolizumab"; "Jyseleca 200 mg film-coated tablets" → "Jyseleca"; None for
    placebos, tests and behavioural interventions (not prior treatments)."""
    name = " ".join(name.split())
    if m := _TYPE_PREFIX.match(name):
        if m.group("type").strip().lower() in _SKIP_TYPES:
            return None
        name = name[m.end():]
    name = _DOSE.sub("", name).strip(" ,;-")
    if not name or "placebo" in name.lower() or len(name) > 80:
        return None
    return name


def _ranked(names) -> list[list]:
    """[[name, number of trials]] by trials (then name); case variants merged, keeping the most common spelling
    (ties: the one that isn't all capitals)."""
    trials: dict[str, set] = {}
    spellings: dict[str, Counter] = {}
    for tid, name in names:
        key = strip_accents(name).lower()
        trials.setdefault(key, set()).add(tid)
        spellings.setdefault(key, Counter())[name] += 1
    out = []
    for key, ids in trials.items():
        best = max(spellings[key].items(), key=lambda kv: (kv[1], not kv[0].isupper(), kv[0]))[0]
        out.append([best, len(ids)])
    return sorted(out, key=lambda x: (-x[1], x[0].lower()))


def suggestions(open_trials, all_trials) -> dict:
    """What the Conditions and Prior treatments fields suggest as you type (counts are open trials), plus the
    official Greek → English names for converting Greek typed into the fields (as `make_specs` lists)."""
    from .glossary import make_specs

    pairs = greek_english_pairs(all_trials)
    english_of = {strip_accents(g).lower(): e for g, e in pairs}
    conditions = _ranked((t["trial_id"], " ".join(c.split())) for t in open_trials
                         for c in [*(t.get("conditions_en") or []), *(t.get("conditions_el") or [])] if c.strip())
    for row in conditions:  # Greek names carry their English name
        row.append(english_of.get(strip_accents(_clean(row[0])).lower()) if _GREEK.search(row[0]) else None)
    treatments = _ranked((t["trial_id"], n) for t in open_trials for i in t.get("interventions") or []
                         if (n := _treatment(i)))
    conditions = [c for c in conditions if len(c[0]) <= 120]  # official titles of 600+ characters aren't names
    return {"conditions": conditions, "treatments": treatments,
            "names": [[[list(w) for w in spec], en] for spec, en in make_specs(pairs)]}


def compile_names(names: list) -> list:
    """`suggestions()["names"]` → compiled patterns for glossary.to_english(names=...)."""
    from .glossary import compile_specs

    return compile_specs([([tuple(w) for w in spec], en) for spec, en in names])


def convert_field(text: str, names: list | None = None) -> dict:
    """Greek typed into a field (a condition, a treatment) → English with the glossary and the official CTIS names,
    as the description is converted without a model. web/engine/engine.js convert() is the same."""
    from .demographics import is_greek
    from .glossary import to_english

    text = " ".join(text.split())
    if not is_greek(text):
        return {"text": text, "applied": [], "changed": False, "method": None}
    out, applied = to_english(text, names=names)
    return {"text": out, "applied": applied, "changed": out != text, "method": "glossary" if out != text else None}
