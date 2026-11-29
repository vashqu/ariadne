"""Age, sex and region from a patient description (English or Greek), with regexes and the region dictionary.

These are always read from the original text, never from a translation: translation can flip them (Qwen 4B turned
"Α 55 ετών", Α = άνδρας, into "F 55 years old"). They become hard filters, so they must be reliable.
"""

from __future__ import annotations

import re

from ingest.regions import region_from_city

from .text import strip_accents

# --- language --------------------------------------------------------------------------------------

_GREEK_LETTER = re.compile(r"[α-ωά-ώΑ-ΩΆ-Ώ]")
_LATIN_LETTER = re.compile(r"[a-zA-Z]")


def is_greek(text: str) -> bool:
    """Greek if most letters at the start are Greek ("β-hCG" in an English text must not count)."""
    head = text[:200]
    return len(_GREEK_LETTER.findall(head)) > len(_LATIN_LETTER.findall(head))


# --- age / sex -------------------------------------------------------------------------------------

_AGE = re.compile(r"\b(\d+(?:\.\d+)?)\s*-?\s*(year|yr|y/o|yo|y\.o\.|month|week|day)s?\b(?:[- ]old)?", re.I)
_AGE_SEX = re.compile(r"^\D{0,20}?\b(\d+)\s*(?:yo|y/o)?\s*([MF])\b")  # "48 M with...", "74M hx of", "22yo F"
# "I am 34", "she is 76": a bare number after a person as subject. Not "BMI is 40" (the subject must be a person).
_AGE_BARE = re.compile(r"\b(?:i am|i'm|she is|he is|she's|he's|aged)\s+(\d{1,3})\b(?!\s*(?:%|kg|cm|lb|mg|times|[.,]\d))",
                       re.I)
_FEMALE = re.compile(r"\b(woman|female|girl|lady|she|her|mother|pregnant)\b", re.I)
_MALE = re.compile(r"\b(man|male|boy|gentleman|he|his|him)\b", re.I)
# Greek, matched on accent-free lowercase text: "45 ετών", "5 μηνών"; "Γυναίκα", "η ασθενής", "Αγόρι", "Άρρεν".
_AGE_EL = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(ετων|ετους|χρονων|μηνων|εβδομαδων|ημερων)\b")
# "τώρα είμαι 34", "η γιαγιά μου είναι 76": a bare number after είμαι/είναι, not a measurement ("είναι 8,4%").
_AGE_BARE_EL = re.compile(r"\b(?:ειμαι|ειναι|ημουν|κλεισα|εκλεισε)\s+(\d{1,3})\b"
                          r"(?!\s*(?:%|κιλ|kg|cm|εκ|φορ|ωρ|λεπτ|μερ|ημερ|εβδομ|μην|mg|ml|[.,]\d))")
_FEMALE_EL = re.compile(r"\b(γυναικα|θηλυ|κοριτσι|κοπελα|εγκυος|η ασθενης|η μητερα μου|η γιαγια μου|η κορη μου|"
                        r"η γυναικα μου|η συζυγος μου|η αδερφη μου|η αδελφη μου)\b")
_MALE_EL = re.compile(r"\b(ανδρας|ανδρα|αρρεν|αγορι|ο ασθενης|αγροτης|πατερας μου|ο αντρας μου|ο γιος μου|"
                      r"ο παππους μου|ο συζυγος μου|ο αδερφος μου|ο αδελφος μου)\b")
_SEX_ABBR_EL = re.compile(r"^\s*([αγ])\s*,?\s*\d+\s*ετων")  # clinician notes: "Α 64 ετών" / "Γ 58 ετών"


def age_sex(description: str) -> tuple[float | None, str | None]:
    """Age (years) and sex as stated in an English or Greek description; None when not stated."""
    if is_greek(description):
        return _age_sex_el(description)
    age = sex = None
    if m := _AGE_SEX.search(description):
        return float(m.group(1)), "male" if m.group(2) == "M" else "female"
    if m := _AGE.search(description):
        div = {"month": 12, "week": 52, "day": 365}.get(m.group(2).lower(), 1)
        age = float(m.group(1)) / div
    elif m := _AGE_BARE.search(description):
        age = float(m.group(1))
    head = description[:300]
    f, mm = _FEMALE.search(head), _MALE.search(head)
    if f and (not mm or f.start() < mm.start()):
        sex = "female"
    elif mm:
        sex = "male"
    return age, sex


def _age_sex_el(description: str) -> tuple[float | None, str | None]:
    low = re.sub(r"σ\b", "ς", strip_accents(description).lower())  # word-final sigma, so the patterns can use ς
    age = sex = None
    if m := _AGE_EL.search(low):
        div = {"μηνων": 12, "εβδομαδων": 52, "ημερων": 365}.get(m.group(2), 1)
        age = float(m.group(1).replace(",", ".")) / div
    elif m := _AGE_BARE_EL.search(low):
        age = float(m.group(1))
    if m := _SEX_ABBR_EL.match(low):
        return age, "male" if m.group(1) == "α" else "female"
    head = low[:300]
    f, mm = _FEMALE_EL.search(head), _MALE_EL.search(head)
    if f and (not mm or f.start() < mm.start()):
        sex = "female"
    elif mm:
        sex = "male"
    return age, sex


# --- region ----------------------------------------------------------------------------------------

# A place is only read after a "lives in" cue: city names are also ordinary words ("Πύργος", "Δράμα", "Εξοχή").
_LIVES_EL = re.compile(r"\b(?:μενω|μενουμε|μενει|μενουν|ζω|ζουμε|ζει|κατοικω|κατοικουμε|κατοικει|ειμαι απο|"
                       r"ειμαστε απο|ειναι απο)\s+(?:(?:στη|στην|στο|στον|στα|στις|στους|σε)\s+)?([^\s.,;!?]+)"
                       r"(?:\s+([^\s.,;!?]+))?")
_LIVES_EN = re.compile(r"\b(?:live|lives|living|based|reside|resides|residing)\s+(?:in|near)\s+([^\s.,;!?]+)"
                       r"(?:\s+([^\s.,;!?]+))?", re.I)


def region_from_text(description: str) -> str | None:
    """The region of a place the patient says they live in ("Μένω στην Πάτρα" → western_greece)."""
    low = strip_accents(description).lower()
    for m in [*_LIVES_EL.finditer(low), *_LIVES_EN.finditer(low)]:
        first, second = m.group(1), m.group(2)
        if second and (r := region_from_city(f"{first} {second}")) and not region_from_city(first):
            return r  # two-word names: "Νέα Σμύρνη"
        if r := region_from_city(first):
            return r
    return None


def sentences(description: str) -> list[str]:
    """Sentences of three or more words, used as extra queries (multi-query search)."""
    return [s for s in re.split(r"(?<=[.!?])\s+", description) if len(s.split()) >= 3]
