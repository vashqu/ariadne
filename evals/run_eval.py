"""Run the retrieval evals on TREC Clinical Trials 2021 + 2022 (DESIGN §6).

  uv run python -m evals.trec                          # once: fetch judged trials, build data/evals/index/
  uv run python -m evals.run_eval                      # English runs (A and its variants)
  uv run python -m evals.run_eval --runs A,C --greek   # Greek runs on the translated topics
  uv run python -m evals.run_eval --runs B --translator ollama:qwen3.5:4b --greek

Writes a Markdown report to evals/reports/ and per-topic scores to data/evals/runs/.

Runs (all search every trial status, no region filter, since TREC trials are worldwide):
  A          English description → BM25 + MedCPT int8 → RRF    (upper bound for the Greek pipeline)
  A-bm25     BM25 only
  A-dense    MedCPT only
  A-float    float32 vectors instead of int8
  A-neg      no-LLM negation: negated findings removed from the query
  A-filter   age/sex hard filters, taken from the description with a regex
  A-multi    multi-query: description + each sentence as its own query
  A-filter-multi  both of the above
  B          Greek → Qwen (Ollama) → same as A
  C          Greek → Opus-MT → same as A
  A-el       Greek description searched as-is, no translation (shows why translation is needed)
"""

from __future__ import annotations

import argparse
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from core.bm25 import BM25Shards
from core.negation import detect
from core.search import Filters, SearchIndex

from . import metrics
from .trec import ALL_STATUSES, EVAL_DIR, INDEX_DIR, load_qrels, load_topics

ROOT = Path(__file__).resolve().parent
GREEK_TOPICS = ROOT / "topics_el.md"
REPORT_DIR = ROOT / "reports"
RUNS_DIR = EVAL_DIR / "runs"
N_RESULTS = 100


@dataclass
class RunSpec:
    name: str
    greek: bool = False
    translator: str | None = None
    bm25: bool = True
    dense: bool = True
    use_float: bool = False
    negation: bool = False
    filters: bool = False
    multi: bool = False


RUNS = {
    "A": RunSpec("A"),
    "A-bm25": RunSpec("A-bm25", dense=False),
    "A-dense": RunSpec("A-dense", bm25=False),
    "A-float": RunSpec("A-float", use_float=True),
    "A-neg": RunSpec("A-neg", negation=True),
    "A-filter": RunSpec("A-filter", filters=True),
    "A-multi": RunSpec("A-multi", multi=True),
    "A-filter-multi": RunSpec("A-filter-multi", filters=True, multi=True),
    "A-el": RunSpec("A-el", greek=True),
    "B": RunSpec("B", greek=True),  # translator from --translator
    "C": RunSpec("C", greek=True, translator="opus-mt"),
}
ENGLISH_DEFAULT = ["A", "A-bm25", "A-dense", "A-float", "A-neg", "A-filter", "A-multi"]

# --- age / sex from the description (TREC topics state them in the first sentence) ---------------

_AGE = re.compile(r"\b(\d+(?:\.\d+)?)\s*-?\s*(year|yr|y/o|yo|y\.o\.|month|week|day)s?\b(?:[- ]old)?", re.I)
_AGE_SEX = re.compile(r"^\D{0,20}?\b(\d+)\s*(?:yo|y/o)?\s*([MF])\b")  # "48 M with...", "74M hx of", "22yo F"
_FEMALE = re.compile(r"\b(woman|female|girl|lady|she|her|mother|pregnant)\b", re.I)
_MALE = re.compile(r"\b(man|male|boy|gentleman|he|his|him)\b", re.I)
# Greek, matched on accent-free lowercase text: "45 ετών", "5 μηνών"; "Γυναίκα", "η ασθενής", "Αγόρι", "Άρρεν".
_AGE_EL = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(ετων|ετουσ|ετους|χρονων|μηνων|εβδομαδων|ημερων)\b")
_FEMALE_EL = re.compile(r"\b(γυναικα|θηλυ|κοριτσι|κοπελα|εγκυοσ|εγκυος|η ασθενησ|η ασθενης|η μητερα μου|η γιαγια μου)\b")
_MALE_EL = re.compile(r"\b(ανδρασ|ανδρας|ανδρα|αρρεν|αγορι|ο ασθενησ|ο ασθενης|αγροτησ|αγροτης|πατερασ μου|πατερας μου|"
                      r"ο αντρασ μου|ο αντρας μου|ο γιοσ μου|ο γιος μου)\b")
_SEX_ABBR_EL = re.compile(r"^\s*([αγ])\s*,?\s*\d+\s*ετων")  # clinician notes: "Α 64 ετών" / "Γ 58 ετών"


def age_sex(description: str) -> tuple[float | None, str | None]:
    """Age and sex as stated in an English or Greek description (TREC states them in the first sentence)."""
    head = description[:200]  # Greek if most letters are Greek ("β-hCG" in English text must not count)
    if len(re.findall(r"[α-ωά-ώΑ-ΩΆ-Ώ]", head)) > len(re.findall(r"[a-zA-Z]", head)):
        return _age_sex_el(description)
    age = sex = None
    if m := _AGE_SEX.search(description):
        return float(m.group(1)), "male" if m.group(2) == "M" else "female"
    if m := _AGE.search(description):
        unit = m.group(2).lower()
        div = {"month": 12, "week": 52, "day": 365}.get(unit, 1)
        age = float(m.group(1)) / div
    head = description[:300]
    f, mm = _FEMALE.search(head), _MALE.search(head)
    if f and (not mm or f.start() < mm.start()):
        sex = "female"
    elif mm:
        sex = "male"
    return age, sex


def _age_sex_el(description: str) -> tuple[float | None, str | None]:
    from core.text import strip_accents

    low = strip_accents(description).lower()
    age = sex = None
    if m := _AGE_EL.search(low):
        div = {"μηνων": 12, "εβδομαδων": 52, "ημερων": 365}.get(m.group(2), 1)
        age = float(m.group(1).replace(",", ".")) / div
    if m := _SEX_ABBR_EL.match(low):
        return age, "male" if m.group(1) == "α" else "female"
    head = low[:300]
    f, mm = _FEMALE_EL.search(head), _MALE_EL.search(head)
    if f and (not mm or f.start() < mm.start()):
        sex = "female"
    elif mm:
        sex = "male"
    return age, sex


def sentences(description: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", description) if len(s.split()) >= 3]


# --- running ---------------------------------------------------------------------------------------

_GREEK_HEAD = re.compile(r"^(\S+)\s*·\s*reviewed:\s*(yes|no)\s*$", re.I)


def load_greek(include_drafts: bool) -> dict[str, str]:
    """evals/topics_el.md: `## <id> · reviewed: yes|no`, an English `>` quote (ignored), then the Greek text."""
    if not GREEK_TOPICS.exists():
        return {}
    out = {}
    for block in re.split(r"^## ", GREEK_TOPICS.read_text(), flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = _GREEK_HEAD.match(head.strip())
        if not m:
            continue
        el = " ".join(" ".join(line for line in body.splitlines() if not line.lstrip().startswith(">")).split())
        if el and (m.group(2).lower() == "yes" or include_drafts):
            out[m.group(1)] = el
    return out


def run(spec: RunSpec, index: SearchIndex, topics: dict[str, str], qrels, log=print,
        statuses: tuple[str, ...] = ALL_STATUSES) -> dict[str, dict]:
    """`qrels` maps topic id → {trial id: grade}; `statuses` limits which trials are searched."""
    ids = list(topics)
    texts = [topics[i] for i in ids]
    originals = list(texts)
    if spec.translator:
        from .translate import translate_all

        texts = translate_all(spec.translator, texts, log)
    per_topic = {}
    queries_all, negated_all, filters_all = [], [], []
    for tid, t, orig in zip(ids, texts, originals):
        neg = detect(t) if spec.negation else None
        main = neg.positive_text if neg else t
        queries_all.append([main] + (sentences(main) if spec.multi else []))
        negated_all.append(neg.negated if neg else [])
        # Age/sex come from the original text, as the step 4 parser will do: translation can flip them
        # (Qwen 4B turned "Α 55 ετών", Α = άνδρας, into "F 55 years old").
        age, sex = age_sex(orig) if spec.filters else (None, None)
        filters_all.append(Filters(age=age, sex=sex, statuses=statuses))

    # Encode every query once, in batches.
    flat = [q for qs in queries_all for q in qs]
    qvecs_flat = index.encoder.encode(flat) if spec.dense else None
    start = 0
    t0 = time.time()
    for tid, t, qs, neg, f in zip(ids, texts, queries_all, negated_all, filters_all):
        qv = qvecs_flat[start:start + len(qs)] if qvecs_flat is not None else None
        start += len(qs)
        resp = index.search(qs, f, k=100, n=N_RESULTS, negated=neg, use_bm25=spec.bm25, use_dense=spec.dense,
                            use_float=spec.use_float, qvecs=qv, explain=False)
        ranked = [r.trial["trial_id"] for r in resp.results]
        per_topic[tid] = {"query": t, "ranked": ranked, **metrics.score_topic(ranked, qrels.get(tid, {}))}
    log(f"[eval] {spec.name}: {len(ids)} topics in {time.time() - t0:.1f}s")
    return per_topic


def translation_scores(spec: RunSpec, per_topic: dict, english: dict[str, str], index: SearchIndex) -> dict:
    bm = BM25Shards([index.shard(s).bm25 for s in index.shards_for(ALL_STATUSES)])
    chrf, keep = [], []
    for tid, row in per_topic.items():
        chrf.append(metrics.chrf(row["query"], english[tid]))
        keep.append(metrics.term_preservation(row["query"], metrics.key_terms(english[tid], bm.idf)))
    return {"chrF": metrics.mean(chrf), "terms_kept": metrics.mean(keep)}


def summarize(name: str, per_topic: dict) -> dict:
    rows = per_topic.values()
    return {"run": name, "topics": len(per_topic), **{m: metrics.mean(r[m] for r in rows)
                                                       for m in ("ndcg@10", "p@10", "recall@100")}}


def report(results: dict[str, dict], extra: dict[str, dict], baseline: str, path: Path, note: str) -> str:
    lines = [f"# Eval report — {time.strftime('%Y-%m-%d %H:%M')}", "", note, "",
             "| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |",
             "|---|---|---|---|---|---|---|"]
    for name, per in results.items():
        s = summarize(name, per)
        e = extra.get(name, {})
        chrf = f"{e['chrF']:.1f}" if "chrF" in e else ""
        kept = f"{e['terms_kept']:.0%}" if "terms_kept" in e else ""
        lines.append(f"| {name} | {s['topics']} | {s['ndcg@10']:.3f} | {s['p@10']:.3f} | {s['recall@100']:.3f} | {chrf} | {kept} |")
    if baseline in results and len(results) > 1:
        lines += ["", f"Difference from **{baseline}** on the same topics (nDCG@10, mean and 95% paired bootstrap "
                  "interval; an interval that excludes 0 is a real difference):", "",
                  "| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |", "|---|---|---|---|---|"]
        base = results[baseline]
        for name, per in results.items():
            if name == baseline:
                continue
            common = [t for t in per if t in base]
            cells = []
            for m in ("ndcg@10", "recall@100"):
                d, lo, hi = metrics.paired_bootstrap([base[t][m] for t in common], [per[t][m] for t in common])
                cells += [f"{d:+.3f}", f"[{lo:+.3f}, {hi:+.3f}]"]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
    out = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="TREC Clinical Trials retrieval evals")
    ap.add_argument("--runs", help="comma-separated run names (default: English runs)")
    ap.add_argument("--greek", action="store_true", help="restrict every run to topics with a Greek translation")
    ap.add_argument("--include-drafts", action="store_true", help="also use Greek translations not yet reviewed")
    ap.add_argument("--translator", help="translator for run B, e.g. ollama:qwen3.5:4b")
    ap.add_argument("--filters", action="store_true", help="add age/sex filters to every run")
    ap.add_argument("--multi", action="store_true", help="add multi-query to every run")
    ap.add_argument("--name", default="", help="suffix for the report file name")
    a = ap.parse_args()

    names = a.runs.split(",") if a.runs else ENGLISH_DEFAULT
    topics = {t.id: t.text for t in load_topics()}
    qrels = load_qrels()
    greek = load_greek(a.include_drafts)
    if a.greek or any(RUNS[n].greek for n in names):
        if not greek:
            raise SystemExit(f"no Greek topics in {GREEK_TOPICS} (reviewed, or pass --include-drafts)")
        topics = {k: v for k, v in topics.items() if k in greek}
    index = SearchIndex(INDEX_DIR)

    results, extra = {}, {}
    for n in names:
        spec = RUNS[n]
        if n == "B":
            if not a.translator:
                raise SystemExit("run B needs --translator ollama:<model>")
            spec = RunSpec(f"B ({a.translator.split(':', 1)[1]})", greek=True, translator=a.translator)
        if a.filters or a.multi:
            from dataclasses import replace

            spec = replace(spec, name=spec.name + " +" + "+".join(x for x, on in (("filters", a.filters), ("multi", a.multi)) if on),
                           filters=spec.filters or a.filters, multi=spec.multi or a.multi)
        src = {k: greek[k] for k in topics} if spec.greek else topics
        per = run(spec, index, src, qrels)
        results[spec.name] = per
        if spec.translator:
            extra[spec.name] = translation_scores(spec, per, topics, index)
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        (RUNS_DIR / f"{spec.name.replace(' ', '_').replace('(', '').replace(')', '')}.json").write_text(
            json.dumps(per, ensure_ascii=False))

    m = index.manifest["shards"]["all"]
    note = (f"Corpus: {m['trials']} judged TREC trials ({m['chunks']} chunks), re-fetched from ClinicalTrials.gov "
            f"(judgments are from the 2021 snapshot). Top {N_RESULTS} results per topic, k=100 per ranking, RRF k=60."
            + (" Greek translations include unreviewed drafts." if a.include_drafts else ""))
    stamp = time.strftime("%Y-%m-%d")
    path = REPORT_DIR / f"{stamp}{'-' + a.name if a.name else ''}.md"
    print(report(results, extra, next(iter(results)), path, note))
    print(f"→ {path}")


if __name__ == "__main__":
    main()
