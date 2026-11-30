"""Step 6a: what the static (browser) version can do, with no model and with the optional search pack (DESIGN §6, §10).

  uv run python -m evals.run_browser export                    # Greek inputs for the 8-bit translation runs
  <translate them with the 8-bit ONNX models>                  # → data/evals/translations/onnx-*.json (+ timings)
  uv run --with onnxruntime python -m evals.run_browser eval --medcpt-q8 <model_quantized.onnx>

Everything is run as the browser would run it: no LLM; age, sex and region from the regex; negated findings from the
rule detector; queries = text + each sentence ("both", negation "rule"); age/sex filters. Three test sets: the 31
hand-written Greek queries (real index, open trials, native-speaker grades), the 125 Greek TREC topics and the same
125 topics in English (judged TREC corpus, all statuses).

Greek input:
  No model  · Greek as typed              BM25 only. The index is English: only drug names, codes and numbers match.
  No model  · glossary abbreviations      abbreviations replaced by their English reading (ΚΑ → heart failure)
  No model  · glossary + written terms    ...and the glossary's written-out Greek terms too, in any grammatical form
                                          (καρδιακής ανεπάρκειας → heart failure)
  Pack      · Opus-MT 8-bit + MedCPT 8-bit (greedy decoding, or 4 beams), or BM25 only, or the small grk-en model
  Reference · the local app's no-LLM mode: Opus-MT float32 with 4 beams + MedCPT float32
English input: BM25 only (no model) vs BM25 + MedCPT 8-bit (pack) vs float32 (reference).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from core import glossary
from core.conditions import greek_english_pairs
from core.demographics import age_sex, is_greek, region_from_text
from core.embed import QUERY_MAX_TOKENS, QueryEncoder
from core.negation import detect
from core.parse import parse, parse_no_model, profile_queries
from core.schema import PatientProfile
from core.search import OPEN_STATUSES, Filters, SearchIndex
from core.translate import split_sentences

from . import metrics
from .greek_queries import load_judgments, load_queries, pool
from .run_eval import REPORT_DIR, load_greek, report, run_queries
from .run_parse import CachedOpus, judged_share
from .translate import CACHE_DIR as TRANSLATIONS
from .trec import ALL_STATUSES, EVAL_DIR, INDEX_DIR, load_qrels, load_topics

OUT = EVAL_DIR / "browser"
INPUTS = OUT / "inputs.json"
TIMINGS = OUT / "timings.json"
# 8-bit translation runs: cache file name → label
PACK_TRANSLATIONS = {
    "onnx-tc-big-el-en-q8-greedy": "Opus-MT big 8-bit, greedy",
    "onnx-tc-big-el-en-q8-beam4": "Opus-MT big 8-bit, 4 beams",
    "onnx-grk-en-q8-greedy": "Opus-MT small (grk-en) 8-bit, greedy",
    "onnx-grk-en-q8-beam4": "Opus-MT small (grk-en) 8-bit, 4 beams",
    # the same model run by the site itself (Transformers.js, WebAssembly, merged decoder), from tests/test_pack_e2e.py
    "browser-tc-big-el-en-q8-greedy": "Opus-MT big 8-bit, greedy, in the browser",
}
PYTHON_PACK, BROWSER_PACK = ("Pack · Opus-MT big 8-bit, greedy + MedCPT 8-bit",
                             "Pack · Opus-MT big 8-bit, greedy, in the browser + MedCPT 8-bit")


def _key(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


def greek_texts() -> tuple[dict[str, str], dict[str, str]]:
    return {q: v["el"] for q, v in load_queries().items()}, load_greek(include_drafts=False)


def opus_source(text: str) -> str:
    """What the no-LLM parser hands to the translator: Greek abbreviations written out in Greek."""
    text = " ".join(text.split())
    return glossary.expand(text, glossary.find(text))


# --- no model ---------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def ctis_names() -> list:
    """The official Greek → English condition names of the CTIS trials in the real index (core/conditions.py)."""
    ix = SearchIndex()
    trials = [t for name in ix.manifest["shards"] for t in ix.shard(name).trials]
    return glossary.compile_specs(glossary.make_specs(greek_english_pairs(trials)))


def no_model_profile(text: str, mode: str) -> PatientProfile:
    """mode: raw (Greek as typed) | abbreviations (glossary abbreviations only) | terms (what the site ships,
    core.parse.parse_no_model) | names (terms + the official CTIS condition names)."""
    if mode in ("terms", "names"):
        return parse_no_model(text, names=ctis_names() if mode == "names" else None).profile
    text = " ".join(text.split())
    age, sex = age_sex(text)
    text_en = glossary.to_english(text, written_terms=False)[0] if mode == "abbreviations" and is_greek(text) else text
    return PatientProfile(text_en=text_en, negated=detect(text_en).negated, age=age, sex=sex,
                          region=region_from_text(text))


# --- 8-bit MedCPT query encoder ----------------------------------------------------------------------

class OnnxQueryEncoder:
    """MedCPT query encoder from an ONNX file (the browser's model), same tokenizer and CLS pooling."""

    def __init__(self, path: Path, threads: int = 0):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
        self.inputs = [i.name for i in self.session.get_inputs()]
        self.tokenizer = QueryEncoder().tokenizer

    def encode(self, queries: list[str], batch_size: int = 32) -> np.ndarray:
        out = []
        for i in range(0, len(queries), batch_size):
            enc = self.tokenizer(list(queries[i:i + batch_size]), truncation=True, padding=True,
                                 max_length=QUERY_MAX_TOKENS, return_tensors="np")
            hidden = self.session.run(None, {k: enc[k].astype(np.int64) for k in self.inputs})[0]
            out.append(hidden[:, 0, :].astype(np.float32))
        return np.concatenate(out) if out else np.zeros((0, 768), dtype=np.float32)


# --- runs -------------------------------------------------------------------------------------------

def _topics(profiles: dict[str, PatientProfile], statuses) -> dict[str, tuple]:
    return {t: (profile_queries(p, extra="both", negation="rule"), Filters(age=p.age, sex=p.sex, statuses=statuses),
                p.negated) for t, p in profiles.items()}


def _cached(name: str):
    path = TRANSLATIONS / f"{name}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}

    def translate(source: str) -> str:
        return cache[_key(source)]  # KeyError: run the translation step first
    return translate, bool(cache)


def greek_runs(texts: dict[str, str], index: SearchIndex, q8: OnnxQueryEncoder | None, qrels, statuses,
               english: dict[str, str] | None = None) -> tuple[dict[str, dict], dict[str, float]]:
    """`q8` None: the reference and the no-model runs only."""
    """Returns (per-run per-topic scores, chrF of each translation against the English original when known)."""
    runs: dict[str, dict] = {}
    chrf: dict[str, float] = {}
    fp32 = index.encoder

    def translated(name: str, translate) -> dict[str, PatientProfile]:
        profiles = {t: parse(x, use_llm=False, translate=translate).profile for t, x in texts.items()}
        if english:
            chrf[name] = metrics.mean(metrics.chrf(profiles[t].text_en, english[t]) for t in profiles)
        return profiles

    ref = translated("Reference: Opus-MT float32, 4 beams", CachedOpus())
    runs["Reference · Opus-MT float32 4 beams + MedCPT float32"] = run_queries(
        "reference", index, _topics(ref, statuses), qrels)
    index._encoder = q8 or fp32
    for name, label in PACK_TRANSLATIONS.items() if q8 else []:
        translate, ok = _cached(name)
        if not ok:
            continue
        prof = translated(label, translate)
        runs[f"Pack · {label} + MedCPT 8-bit"] = run_queries(name, index, _topics(prof, statuses), qrels)
        if name == "onnx-tc-big-el-en-q8-greedy":
            runs[f"Pack · {label}, BM25 only (no MedCPT)"] = run_queries(
                name + "-bm25", index, _topics(prof, statuses), qrels, dense=False)
    index._encoder = fp32
    for mode, label in (("raw", "Greek as typed"), ("abbreviations", "glossary abbreviations → English"),
                        ("terms", "glossary abbreviations + written-out terms → English"),
                        ("names", "glossary + official CTIS condition names → English")):
        prof = {t: no_model_profile(x, mode) for t, x in texts.items()}
        runs[f"No model · {label}"] = run_queries(mode, index, _topics(prof, statuses), qrels, dense=False)
    return runs, chrf


def english_runs(texts: dict[str, str], index: SearchIndex, q8: OnnxQueryEncoder, qrels) -> dict[str, dict]:
    prof = {t: parse(x, use_llm=False).profile for t, x in texts.items()}
    topics = _topics(prof, ALL_STATUSES)
    runs = {"Reference · BM25 + MedCPT float32": run_queries("en-ref", index, topics, qrels)}
    fp32, index._encoder = index.encoder, q8
    runs["Pack · BM25 + MedCPT 8-bit"] = run_queries("en-q8", index, topics, qrels)
    index._encoder = fp32
    runs["No model · BM25 only"] = run_queries("en-bm25", index, topics, qrels, dense=False)
    return runs


def compare(results: dict[str, dict], a: str, b: str) -> str:
    common = [t for t in results[a] if t in results[b]]
    cells = []
    for m in ("ndcg@10", "recall@100"):
        d, lo, hi = metrics.paired_bootstrap([results[a][t][m] for t in common], [results[b][t][m] for t in common])
        cells.append(f"{m} {d:+.3f} [{lo:+.3f}, {hi:+.3f}]")
    return f"- **{b}** vs **{a}**: " + "; ".join(cells)


def encode_speed(q8: OnnxQueryEncoder, queries: list[str]) -> str:
    """Native CPU, one query at a time (as the browser encodes them), 1 thread and all threads."""
    import onnxruntime as ort

    lines = []
    for threads in (1, 0):
        enc = OnnxQueryEncoder(Path(q8.session._model_path), threads) if threads else q8
        enc.encode(queries[:2])
        t0 = time.perf_counter()
        for q in queries:
            enc.encode([q])
        ms = (time.perf_counter() - t0) / len(queries) * 1000
        lines.append(f"{ms:.0f} ms per query with {'1 thread' if threads else 'all threads'}")
    return f"MedCPT 8-bit, native onnxruntime {ort.__version__}: " + ", ".join(lines)


# --- commands ---------------------------------------------------------------------------------------

def export() -> None:
    queries, trec_el = greek_texts()
    items = {}
    for text in [*queries.values(), *trec_el.values()]:
        src = opus_source(text)
        items[_key(src)] = split_sentences(src)
    OUT.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(json.dumps(items, ensure_ascii=False, indent=1))
    n = sum(len(v) for v in items.values())
    print(f"[browser] {len(items)} Greek descriptions, {n} sentences → {INPUTS}")


def evaluate(q8_path: Path | None, do_pool: bool) -> None:
    """Without `q8_path`: the reference and the no-model runs only (report …-browser-no-model.md)."""
    q8 = OnnxQueryEncoder(q8_path) if q8_path else None
    queries, trec_el = greek_texts()
    trec_en = {t.id: t.text for t in load_topics()}
    english = {t: trec_en[t] for t in trec_el}
    stamp = time.strftime("%Y-%m-%d")
    path = REPORT_DIR / f"{stamp}-browser{'' if q8 else '-no-model'}.md"
    sections = [f"# Browser version (step 6a): no model vs search pack — {time.strftime('%Y-%m-%d %H:%M')}", "",
                "See evals/run_browser.py for the configurations. Δ columns compare each run with the first row "
                "(paired bootstrap, 95% interval)."]

    real = SearchIndex()
    q_qrels = load_judgments()
    res_q, _ = greek_runs(queries, real, q8, q_qrels, OPEN_STATUSES)
    sections += ["", "## Hand-written Greek queries (31, real index, open trials)", "",
                 report(res_q, {}, next(iter(res_q)), path, "Native-speaker grades; unjudged results count as not "
                        "relevant (see judged share below).").split("\n", 2)[2]]
    sections += judged_share(res_q, q_qrels)
    if do_pool:  # the no-model runs had the lowest judged share (38-52% of their top 10)
        pool(results={k: v for k, v in res_q.items() if k.startswith("No model")})

    trec = SearchIndex(INDEX_DIR)
    qrels = load_qrels()
    res_t, chrf = greek_runs(trec_el, trec, q8, qrels, ALL_STATUSES, english)
    sections += ["", "## Greek TREC topics (125, judged TREC corpus)", "",
                 report(res_t, {}, next(iter(res_t)), path, "").split("\n", 2)[2],
                 "Translation quality, chrF against the English original:", ""]
    sections += [f"- {k}: {v:.1f}" for k, v in chrf.items()]
    if q8 is None:
        sections += ["", "## No model: written-out terms vs + CTIS names", "",
                     compare(res_q, "No model · glossary abbreviations + written-out terms → English",
                             "No model · glossary + official CTIS condition names → English"),
                     compare(res_t, "No model · glossary abbreviations + written-out terms → English",
                             "No model · glossary + official CTIS condition names → English")]
        path.write_text("\n".join(sections) + "\n")
        print("\n".join(sections) + f"\n→ {path}")
        return

    res_e = english_runs(english, trec, q8, qrels)
    sections += ["", "## English TREC topics (same 125)", "", report(res_e, {}, next(iter(res_e)), path, "").split("\n", 2)[2]]

    sections += ["", "## Pack vs no model", ""]
    for res in (res_q, res_t):
        best_none = max((k for k in res if k.startswith("No model")), key=lambda k: metrics.mean(
            r["ndcg@10"] for r in res[k].values()))
        for k in res:
            if k.startswith("Pack"):
                sections.append(compare(res, best_none, k))
    sections.append(compare(res_e, "No model · BM25 only", "Pack · BM25 + MedCPT 8-bit"))
    if BROWSER_PACK in res_q:
        sections += ["", "## The pack in the browser vs in Python", "",
                     "Same 8-bit files; WebAssembly and native onnxruntime round differently, which can change a word "
                     "where two are nearly tied.", ""]
        sections += [compare(res, PYTHON_PACK, BROWSER_PACK) for res in (res_q, res_t)]

    sections += ["", "## Speed (this machine, native)", "", "- " + encode_speed(q8, [q for p in queries.values()
                                                                                  for q in split_sentences(p)][:60])]
    if TIMINGS.exists():
        for name, t in json.loads(TIMINGS.read_text()).items():
            sections.append(f"- {PACK_TRANSLATIONS.get(name, name)}: {t['ms_per_sentence']:.0f} ms per sentence, "
                            f"{t['s_per_description']:.1f} s per description (mean), 1 thread")
    path.write_text("\n".join(sections) + "\n")
    print("\n".join(sections) + f"\n→ {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("export")
    ev = sub.add_parser("eval")
    ev.add_argument("--medcpt-q8", type=Path, help="MedCPT query encoder, model_quantized.onnx (without it: the "
                    "reference and the no-model runs only)")
    ev.add_argument("--pool", action="store_true", help="add the no-model runs' top 10 to evals/greek_judgments.md for grading")
    a = ap.parse_args()
    export() if a.cmd == "export" else evaluate(a.medcpt_q8, a.pool)


if __name__ == "__main__":
    main()
