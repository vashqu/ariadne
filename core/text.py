"""Text normalization and tokenization for BM25, exclusion warnings and negation.

Rules are deliberately simple so the browser (JS) version can reproduce them exactly:
1. Unicode NFKD, drop accents (καρκίνος → καρκινος), lowercase, unify minus/plus signs.
2. Biomarker status → single tokens: "HER2-negative", "HER2 (-)", "HER2-" → her2neg; "EGFR-mutant" → egfrpos.
3. Split on anything that isn't a Latin/Greek letter or digit.
4. Drop stopwords (English + Greek), stem with Snowball (English or Greek by script).
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import snowballstemmer

TOKENIZER_VERSION = "2"

_STEM_EN = snowballstemmer.stemmer("english")
_STEM_EL = snowballstemmer.stemmer("greek")

# Biomarkers whose status (positive/negative/...) changes meaning. Longest names first for the regex.
BIOMARKERS = sorted(
    """her2 erbb2 er pr pgr hr egfr alk ros1 kras nras braf pdl1 brca1 brca2 brca msi pik3ca ntrk met ret flt3
    npm1 idh1 idh2 jak2 kit fgfr fgfr1 fgfr2 fgfr3 fgfr4 hbsag hcv hiv cd20 cd19 cd30 cd33 cd38 bcma esr1
    tp53 akt1 pten""".split(),
    key=len,
    reverse=True,
)
_POS = r"positive|pos|mutant|mutated|mutations?|amplified|amplification|overexpress\w*|rearranged|rearrangements?|fusions?|altered|alterations?|θετικ\w*|μεταλλαξ\w*"
_NEG = r"negative|neg|wild[- ]?type|wt|non[- ]?mutated|unmutated|αρνητικ\w*"
_MARKER = "|".join(BIOMARKERS)
# One or more markers ("er/pr", "er and pr"), optional "status"/"expression"/"(", then a polarity.
_BIOMARKER_RE = re.compile(
    rf"(?<![a-z0-9α-ω])(?P<markers>(?:{_MARKER})(?:\s*(?:/|and|και|,)\s*(?:{_MARKER}))*)"
    rf"(?:\s*(?:status|expression|receptor|ihc))?\s*[-:(\s]*\s*"
    rf"(?P<pol>{_POS}|{_NEG}|low|\+{{1,3}}|-(?![a-z0-9α-ω]))(?:\s*\))?(?![a-z0-9α-ω])"
)
_TRIPLE_NEG_RE = re.compile(r"triple[- ]?negative|τριπλ\w*\s+αρνητικ\w*")
# Status written before the marker: "mutation in EGFR", "μετάλλαξη EGFR", "negative for HER2".
_PREFIX_RE = re.compile(
    rf"(?<![a-z0-9α-ω])(?P<pol>mutat\w*|μεταλλαξ\w*|positive|negative|θετικ\w*|αρνητικ\w*)"
    rf"\s+(?:in|of|for|στο|στον|στη|στην|του|της|για|σε)?\s*(?P<marker>{{markers}})(?![a-z0-9α-ω])"
)

_PREFIX_RE = re.compile(_PREFIX_RE.pattern.replace("{markers}", _MARKER))

BIOMARKER_TOKENS = frozenset(
    [f"{m}{p}" for m in BIOMARKERS for p in ("pos", "neg", "low")] + ["triplenegative"]
)

STOPWORDS = frozenset(
    """a an the and or of in on at to for with by from as is are was were be been being this that these those
    it its into than then there their they them he she his her him we our you your i me my not no nor but if
    so such can may might must should will would shall do does did done have has had having any all each other
    some more most also only own same very per via who whom which what when where while about above below
    after before during between under over again further once up down out off both either neither
    ο η το οι τα του της των τον την στο στη στην στον στα στις στους σε και ή να με για από ως που ενώ
    είναι ειναι ήταν ηταν έχει εχει έχουν εχουν ένα ενα μια μία μια ενός ενος μιας αυτό αυτο αυτή αυτη αυτός
    αυτος αυτά αυτα κατά κατα μετά μετα πριν προς χωρίς χωρις όχι οχι δεν μη μην θα ότι οτι τον τη τις τους
    τι κάθε καθε πολύ πολυ
    year years yr yrs old yo aged ετων ετους χρονων χρονια""".split()
)


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def normalize(text: str) -> str:
    """Accent-free, lowercase, with biomarker statuses collapsed into single tokens."""
    text = strip_accents(text).lower()
    text = text.replace("−", "-").replace("–", "-").replace("＋", "+").replace("ς", "σ")
    text = re.sub(r"pd[- ]?l1", "pdl1", text)
    text = re.sub(r"brca\s*1\s*/\s*2", "brca1/brca2", text)
    text = _TRIPLE_NEG_RE.sub(" triplenegative ", text)
    text = _BIOMARKER_RE.sub(_biomarker_sub, text)
    return _PREFIX_RE.sub(lambda m: f" {m.group('marker')}{_polarity(m.group('pol'))} ", text)


def _polarity(pol: str) -> str:
    if pol.startswith("+") or re.fullmatch(_POS, pol) or pol.startswith("mutat"):
        return "pos"
    if pol == "low":
        return "low"
    return "neg"


def _biomarker_sub(m: re.Match) -> str:
    markers = re.split(r"\s*(?:/|and|και|,)\s*", m.group("markers"))
    pol = _polarity(m.group("pol"))
    return " " + " ".join(f"{mk}{pol}" for mk in markers if mk) + " "


_TOKEN_RE = re.compile(r"[a-z0-9α-ω]+")
_GREEK_RE = re.compile(r"[α-ω]")


@lru_cache(maxsize=200_000)
def stem(token: str) -> str:
    if token in BIOMARKER_TOKENS or token.isdigit():
        return token
    if _GREEK_RE.search(token):
        return _STEM_EL.stemWord(token)
    return _STEM_EN.stemWord(token)


def tokenize(text: str | None, keep_stopwords: bool = False) -> list[str]:
    if not text:
        return []
    raw = _TOKEN_RE.findall(normalize(text))
    return [stem(t) for t in raw if keep_stopwords or t not in STOPWORDS]


def contains_phrase(haystack_tokens: list[str], needle_tokens: list[str]) -> bool:
    """True if `needle_tokens` appear contiguously in `haystack_tokens`."""
    n = len(needle_tokens)
    if n == 0 or n > len(haystack_tokens):
        return False
    first = needle_tokens[0]
    return any(haystack_tokens[i] == first and haystack_tokens[i:i + n] == needle_tokens
               for i in range(len(haystack_tokens) - n + 1))
