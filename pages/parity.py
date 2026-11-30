"""Expected outputs for the JavaScript engine (web/engine/), computed by the Python code it ports.

  uv run python -m pages.parity OUT.json [--dense]

tests/test_engine_parity.py writes this fixture, runs tests/js/parity.mjs on it with the built site's data and
requires identical results: tokens, stems, negation, age/sex/region, glossary, the parsed profile, the queries and
the full /api/search response (BM25 path, which is what the site runs without the search pack), and the search
pack's parser (what the translator gets, and the parse with a stand-in translator that marks each sentence). With --dense, a few
searches also use MedCPT query vectors (computed here); those are compared by ranking overlap, because float32 dot
products summed in a different order can swap near-ties.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from api.app import SearchIn, run_search
from core.conditions import compile_names, convert_field, suggestions
from core.demographics import age_sex, is_greek, region_from_text, sentences
from core.glossary import expand, find, to_english
from core.negation import detect
from core.parse import parse, parse_no_model, profile_queries
from core.search import SearchIndex
from core.text import _TOKEN_RE, normalize, stem, tokenize
from core.translate import split_sentences
from evals.greek_queries import load_queries
from evals.run_eval import load_greek
from evals.run_parse import load_gold
from evals.trec import TREC_DIR, load_topics

EDGE_CASES = [
    "62yo woman, HER2-negative breast cancer, no brain metastases, no prior immunotherapy",
    "48 M with type 2 diabetes, non-smoker, HbA1c 8.4%. Lives in Athens.",
    "I am 34 and live in Patras, ER/PR positive, BRCA1/2 mutated, never smoker.",
    "She is 76, lives near Nea Smyrni. Triple negative breast cancer. EGFR wild type, PD-L1 ≥50%.",
    "Patient aged 45, lives in Thessaloniki; not responding to methotrexate, no response to TNF inhibitors.",
    "HER2 (+++), KRAS G12C, ALK-rearranged, MSI-high, HR+/HER2- metastatic breast cancer, 3 month old",
    "Α 64 ετών, ΜΜΚΠ σταδίου IV, EGFR exon 19 del, χωρίς εγκεφαλικές μεταστάσεις",
    "Γ 58 ετών με ΣΔ2 και ΑΥ, ΑΣ 15, ΣΦ 90/λεπτό. Μένω στη Νέα Σμύρνη.",
    "Η γιαγιά μου είναι 81 χρονών, έχει καρδιακής ανεπάρκειας ιστορικό και κολπική μαρμαρυγή. Ζούμε στο Ηράκλειο.",
    "Ασθενής 70 ετών με AY και ΚΑ, χωρίς σακχαρώδη διαβήτη τύπου 2.",
    "Το παιδί μου είναι 5 μηνών και μένουμε στην Πάτρα.",
    "Ο πατέρας μου, αγρότης, 69 ετών, δεν έχει λάβει χημειοθεραπεία, όχι μεταστάσεις, μη καπνιστής.",
    "ΑΡΝΗΤΙΚΟ ΓΙΑ HIV, θετικό EGFR, μετάλλαξη στο BRAF, τριπλά αρνητικός καρκίνος μαστού.",
    "Είμαι 34, ζω στην Αθήνα. Δεν ανταποκρίνεται στη μετφορμίνη αλλά έχει ΧΑΠ.",
    "Η μητέρα μου έχει καρκίνο του μαστού και ΣΔ.",  # decomposed accent: length changes when normalized
    "Είναι 150 ετών.",  # out of range: no age
]


def _parse_json(r) -> dict:
    return {"profile": r.profile.model_dump(), "mode": r.mode, "language": r.language, "glossary": r.glossary,
            "sources": r.sources}


def marked(source: str) -> str:
    """Stand-in translator for the search pack's parser (tests/js/parity.mjs marks the same way)."""
    return " ".join(f"[{s}]" for s in split_sentences(source))


def _body(profile: dict, **extra) -> dict:
    body = {"text_en": profile["text_en"], "conditions": profile.get("conditions", []),
            "biomarkers": profile.get("biomarkers", []), "prior_treatments": profile.get("prior_treatments", []),
            "negated": profile.get("negated", []), "age": profile.get("age"), "sex": profile.get("sex"),
            "regions": [profile["region"]] if profile.get("region") else None, "phases": None,
            "include_closed": False, "n": 20}
    return {**body, **extra}


def build(index: SearchIndex, dense: bool = False) -> dict:
    queries = load_queries()
    greek_trec = load_greek(include_drafts=False)
    # the English TREC originals of the Greek topics, when downloaded (evals.trec.download; the Action does)
    english = {t.id: t.text for t in load_topics()} if (TREC_DIR / "topics2022.xml").exists() else {}
    texts = [*EDGE_CASES, *(q["el"] for q in queries.values()), *greek_trec.values(),
             *(english[t] for t in greek_trec if t in english)]

    text_cases, search_cases = [], []
    for i, text in enumerate(texts):
        r = parse_no_model(text)
        p = r.profile
        text_cases.append({
            "text": text, "tokens": tokenize(text), "is_greek": is_greek(text), "age_sex": list(age_sex(text)),
            "region": region_from_text(text), "sentences": sentences(text), "negation": asdict(detect(text)),
            "glossary": list(to_english(text)), "parse": _parse_json(r),
            "queries": profile_queries(p, extra="both", negation="rule"),
            "mt_input": split_sentences(expand(" ".join(text.split()), find(" ".join(text.split())))),
            "parse_translated": _parse_json(parse(text, use_llm=False, translate=marked)),
        })
        extra = {}
        if i % 7 == 3:
            extra["include_closed"] = True
        if i % 11 == 5:
            extra["phases"] = ["2", "3"]
        if i % 13 == 6:
            extra["regions"] = ["attica", "nowhere"]
        body = _body(p.model_dump(), **extra)
        search_cases.append({"body": body, "response": run_search(index, SearchIn(**body), use_dense=False)})

    # The labelled profiles (conditions, biomarkers, prior treatments): exercises warn terms and notices.
    gold = load_gold()
    for tid, g in gold.items():
        text = queries[tid]["el"] if tid in queries else greek_trec.get(tid)
        if not text:
            continue
        p = parse_no_model(text).profile.model_dump()
        p.update({k: g[k] for k in ("conditions", "biomarkers", "prior_treatments", "negated")})
        body = _body(p)
        search_cases.append({"body": body, "response": run_search(index, SearchIn(**body), use_dense=False)})

    dense_cases = []
    if dense:
        for case in search_cases[16:24]:
            q = case["response"]["queries"]
            qvecs = index.encoder.encode([x.strip() for x in q if x.strip()])
            resp = run_search(index, SearchIn(**case["body"]), use_dense=True, qvecs=qvecs)
            dense_cases.append({"body": case["body"], "qvecs": qvecs.tolist(), "response": resp})

    # Greek typed into the fields: every Greek condition name of the open trials, a few in other grammatical forms,
    # and some treatment names (not Greek: returned unchanged).
    all_trials = [t for name in index.manifest["shards"] for t in index.shard(name).trials]
    sugg = suggestions(index.shard("open").trials, all_trials)
    names = compile_names(sugg["names"])
    field_texts = [c[0] for c in sugg["conditions"] if c[2]] + [
        "πολλαπλού μυελώματος", "καρκίνου του πνεύμονα", "ατοπικής δερματίτιδας", "ΣΔ2", "καρκίνος μαστού",
        "ελκώδης κολίτιδα", "Πνευμονική αρτηριακή υπέρταση (ΠΑΥ)"] + [t[0] for t in sugg["treatments"][:20]]
    field_cases = [{"text": x, "converted": convert_field(x, names)} for x in field_texts if len(x) <= 500]

    trial_texts, words = [], set()
    for name in index.manifest["shards"]:
        for t in index.shard(name).trials:
            for k in ("brief_title_en", "title_en", "title_el", "summary_en", "summary_el"):
                if t.get(k):
                    words.update(_TOKEN_RE.findall(normalize(t[k])))
            for k in ("conditions_en", "conditions_el", "inclusion_en", "inclusion_el", "exclusion_en", "exclusion_el"):
                for c in t.get(k) or []:
                    words.update(_TOKEN_RE.findall(normalize(c)))
                    if name == "open":
                        trial_texts.append([c, tokenize(c)])
    return {"text_cases": text_cases, "search_cases": search_cases, "dense_cases": dense_cases, "field_cases": field_cases,
            "trial_texts": trial_texts, "stems": {w: stem(w) for w in sorted(words)}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--dense", action="store_true")
    a = ap.parse_args()
    fx = build(SearchIndex(), a.dense)
    a.out.write_text(json.dumps(fx, ensure_ascii=False))
    print(f"{len(fx['text_cases'])} texts, {len(fx['search_cases'])} searches, {len(fx['dense_cases'])} with vectors, "
          f"{len(fx['trial_texts'])} criteria, {len(fx['stems'])} words → {a.out}")


if __name__ == "__main__":
    main()
