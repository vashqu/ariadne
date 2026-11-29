"""Step 4 eval: the parser's field accuracy and retrieval with the parsed profile (DESIGN §6).

  uv run python -m evals.run_parse          # parse everything (Qwen, ~1.5 h the first time, then cached), score, search
  uv run python -m evals.run_parse --fields-only

Inputs: the 31 hand-written Greek queries and the 125 Greek TREC topics; correct fields in evals/profiles_gold.md
(reviewed by a native speaker). Four parser modes: LLM / no LLM, each with and without the glossary.

Field accuracy: age and sex exact (age within 10%), lists by word overlap: a label counts as found when a predicted
item contains at least half of its normalized words, and a predicted item counts as correct when at least half of
its words are in some label. Negated findings are compared three ways: the LLM's list, the rule-based detector on
Qwen's translation, and the detector on Opus-MT's translation (the no-LLM mode).

Retrieval: TREC (judged corpus, all statuses) and the Greek queries (real index, open trials), compared with the
step-3 runs B (plain Qwen translation) and C (Opus-MT), all with age/sex filters + multi-query.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

import httpx

from core.negation import detect
from core.parse import PROMPT_VERSION, ParseResult, parse, profile_queries
from core.search import OPEN_STATUSES, Filters, SearchIndex
from core.text import tokenize
from core.translate import DEFAULT_LLM, OLLAMA_URL, OpusMT, ollama_chat

from . import metrics
from .greek_queries import load_judgments, load_queries, pool
from .run_eval import REPORT_DIR, RunSpec, load_greek, report, run, run_queries
from .translate import CACHE_DIR as TRANSLATION_CACHE
from .trec import ALL_STATUSES, EVAL_DIR, INDEX_DIR, load_qrels

ROOT = Path(__file__).resolve().parent
GOLD = ROOT / "profiles_gold.md"
PARSE_CACHE = EVAL_DIR / "parse"
CONFIGS = {"LLM": (True, True), "LLM −glossary": (True, False), "No LLM": (False, True), "No LLM −glossary": (False, False)}
LIST_FIELDS = ("conditions", "biomarkers", "prior_treatments", "negated")
GROUPS = {"Greek queries · patient": "patient", "Greek queries · clinician": "clinician", "TREC (Greek)": "trec"}

# --- labels ----------------------------------------------------------------------------------------

_HEAD = re.compile(r"^(\S+)\s*·\s*(\w+)\s*·\s*reviewed:\s*(yes|no)", re.I)


def _years(v: str) -> float | None:
    if not v:
        return None
    m = re.match(r"([\d.]+)\s*(day|week|month|year)?", v)
    div = {"day": 365, "week": 52, "month": 12}.get(m.group(2) or "year", 1)
    return float(m.group(1)) / div


def load_gold(reviewed_only: bool = True) -> dict[str, dict]:
    out = {}
    for block in re.split(r"^## ", GOLD.read_text(), flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = _HEAD.match(head.strip())
        if not m or (reviewed_only and m.group(3).lower() != "yes"):
            continue
        f = {}
        for line in body.splitlines():
            if line.startswith("- ") and ":" in line:
                k, _, v = line[2:].partition(":")
                f[k.strip()] = v.strip()
        rec = {"set": m.group(2), "age": _years(f.get("age", "")), "sex": f.get("sex") or None,
               "region": f.get("region") or None, "stage": f.get("stage") or None,
               "ecog": int(f["ecog"]) if f.get("ecog") else None,
               "prior_lines": int(f["prior_lines"]) if f.get("prior_lines") else None}
        for k in LIST_FIELDS:
            rec[k] = [x.strip() for x in f.get(k, "").split(";") if x.strip()]
        out[m.group(1)] = rec
    return out


# --- cached model calls ----------------------------------------------------------------------------

class CachedLLM:
    """Ollama calls cached on disk by (prompt version, model, system, user, retry turns)."""

    def __init__(self, model: str, log=print):
        self.model, self.log = model, log
        self.path = PARSE_CACHE / f"{model.replace(':', '_')}.json"
        self.cache = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.calls = self.new = 0

    def __call__(self, system: str, user: str, schema: dict, retry: list[dict]) -> str:
        key = hashlib.sha1(json.dumps([PROMPT_VERSION, self.model, system, user, retry], ensure_ascii=False)
                           .encode()).hexdigest()
        self.calls += 1
        if key not in self.cache:
            t0 = time.time()
            reply = ollama_chat(self.model, system, user, schema, timeout=900, messages=retry)
            self.cache[key] = {"reply": reply, "seconds": round(time.time() - t0, 1), "retry": bool(retry)}
            self.new += 1
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1))
        return self.cache[key]["reply"]

    def unload(self) -> None:
        try:  # free the GPU memory before MedCPT / Opus-MT run (16 GB machines swap otherwise)
            httpx.post(OLLAMA_URL.replace("/chat", "/generate"), json={"model": self.model, "keep_alive": 0}, timeout=60)
        except httpx.HTTPError:
            pass


class CachedOpus:
    """Opus-MT with the step-3 translation cache (same file, keyed by the exact input text)."""

    def __init__(self):
        self.path = TRANSLATION_CACHE / "opus-mt.json"
        self.cache = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.model = None

    def __call__(self, text: str) -> str:
        key = hashlib.sha1(text.encode()).hexdigest()
        if key not in self.cache:
            self.model = self.model or OpusMT()
            self.cache[key] = self.model.translate(text)
            self.path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1))
        return self.cache[key]


def parse_all(texts: dict[str, str], config: str, llm: CachedLLM, opus: CachedOpus, log=print) -> dict[str, ParseResult]:
    use_llm, use_glossary = CONFIGS[config]
    out, t0 = {}, time.time()
    for i, (tid, text) in enumerate(texts.items(), 1):
        out[tid] = parse(text, use_llm=use_llm, use_glossary=use_glossary, llm=llm, translate=opus)
        if i % 20 == 0:
            log(f"[parse] {config}: {i}/{len(texts)} ({time.time() - t0:.0f}s)")
    log(f"[parse] {config}: {len(texts)} descriptions in {time.time() - t0:.0f}s")
    return out


# --- field accuracy --------------------------------------------------------------------------------

def _toks(s: str) -> set[str]:
    return set(tokenize(s))


def list_counts(pred: list[str], gold: list[str]) -> tuple[int, int, int, int]:
    """(correct predictions, predictions, labels found, labels)."""
    pt, gt = [_toks(p) for p in pred], [_toks(g) for g in gold]
    pt, gt = [t for t in pt if t], [t for t in gt if t]
    ok_p = sum(any(len(p & g) >= len(p) / 2 for g in gt) for p in pt)
    ok_g = sum(any(len(g & p) >= len(g) / 2 for p in pt) for g in gt)
    return ok_p, len(pt), ok_g, len(gt)


def _prf(c: list[tuple[int, int, int, int]]) -> tuple[float, float, float]:
    tp_p, n_p, tp_g, n_g = (sum(x[i] for x in c) for i in range(4))
    p = tp_p / n_p if n_p else float("nan")
    r = tp_g / n_g if n_g else float("nan")
    f = 2 * p * r / (p + r) if n_p and n_g and p + r else float("nan")
    return p, r, f


def _scalar(pred, gold, kind: str) -> tuple[bool | None, bool]:
    """(correct, invented): correct is None when there is no label."""
    if gold is None:
        return None, pred is not None
    if pred is None:
        return False, False
    if kind == "age":
        return abs(pred - gold) <= max(0.5, 0.1 * gold), False
    if kind == "stage":
        g, p = _stage_parts(gold), _stage_parts(str(pred))
        ok = bool(g and p) and all(any(_stage_match(x, y) for y in p) for x in g) and \
            all(any(_stage_match(y, x) for x in g) for y in p)
        return ok, False
    return pred == gold, False


_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6"}


def _stage_parts(s: str) -> list[tuple[frozenset, frozenset]]:
    """Each ";"-separated stage as (numbers, words): Roman numerals become Arabic ("IB" = "1B", "IIa" = "2a"),
    parentheses are dropped ("metastatic (lymph nodes)" = "metastatic")."""
    out = []
    for part in s.split(";"):
        part = re.sub(r"\(.*?\)", " ", part).lower()
        nums, words = set(), set()
        for t in re.findall(r"[a-z0-9]+", part):
            if m := re.fullmatch(r"(i{1,3}|iv|vi?)([abc]?)", t):
                nums.add(_ROMAN[m.group(1)] + m.group(2))
            elif re.fullmatch(r"\d+[abc]?", t):
                nums.add(t)
            else:
                words |= _toks(t)
        if nums or words:
            out.append((frozenset(nums), frozenset(words)))
    return out


def _stage_match(a, b) -> bool:
    """Stages with a number match on the number ("NYHA III" = "III"); others on their words ("metastatic")."""
    (na, wa), (nb, wb) = a, b
    if na or nb:
        return na == nb
    return bool(wa & wb) and len(wa & wb) >= len(wa) / 2 and len(wa & wb) >= len(wb) / 2


def field_table(parsed: dict[str, dict[str, ParseResult]], gold: dict[str, dict]) -> list[str]:
    lines = []
    for group, kind in GROUPS.items():
        ids = [t for t, g in gold.items() if g["set"] == kind]
        lines += ["", f"**{group}** ({len(ids)} descriptions)", "",
                  "| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | "
                  "Prior treatments P / R | Negated P / R | Invented age·sex |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for config, per in parsed.items():
            cells, invented = [], 0
            for k in ("age", "sex", "region", "stage", "ecog", "prior_lines"):
                res = [_scalar(getattr(per[t].profile, k), gold[t][k], k) for t in ids]
                scored = [c for c, _ in res if c is not None]
                if k in ("age", "sex"):
                    invented += sum(inv for _, inv in res)
                cells.append(f"{sum(scored)}/{len(scored)}" if scored else "—")
            for k in LIST_FIELDS:
                p, r, _ = _prf([list_counts(getattr(per[t].profile, k), gold[t][k]) for t in ids])
                cells.append("—" if p != p and r != r else f"{p:.2f} / {r:.2f}".replace("nan", "—"))
            lines.append(f"| {config} | " + " | ".join(cells) + f" | {invented} |")
    return lines


def union(a: list[str], b: list[str]) -> list[str]:
    """a, then the items of b that share no word with an item of a (so "brain metastases" isn't counted twice)."""
    seen = [_toks(x) for x in a]
    return a + [x for x in b if not any(_toks(x) & s for s in seen)]


def negation_table(parsed: dict[str, dict[str, ParseResult]], gold: dict[str, dict]) -> list[str]:
    variants = {"LLM (Qwen's list)": lambda t: parsed["LLM"][t].profile.negated,
                "Rule detector on Qwen's translation": lambda t: detect(parsed["LLM"][t].profile.text_en).negated,
                "Union: Qwen's list + rule detector on Qwen's translation":
                    lambda t: union(parsed["LLM"][t].profile.negated, detect(parsed["LLM"][t].profile.text_en).negated),
                "Rule detector on Opus-MT's translation (no-LLM mode)": lambda t: parsed["No LLM"][t].profile.negated}
    lines = ["", "| Negated findings | " + " | ".join(f"{g} P / R / F1" for g in GROUPS) + " |",
             "|---|" + "---|" * len(GROUPS)]
    for name, fn in variants.items():
        cells = []
        for kind in GROUPS.values():
            ids = [t for t, g in gold.items() if g["set"] == kind]
            p, r, f = _prf([list_counts(fn(t), gold[t]["negated"]) for t in ids])
            cells.append(f"{p:.2f} / {r:.2f} / {f:.2f}".replace("nan", "—"))
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines


def reliability(parsed: dict[str, dict[str, ParseResult]], llm: CachedLLM) -> list[str]:
    res = list(parsed["LLM"].values())
    fallbacks = sum(r.mode != "llm" for r in res)
    entries = list(llm.cache.values())
    first = [e["seconds"] for e in entries if not e["retry"]]
    retries = sum(e["retry"] for e in entries)
    return ["", f"- Qwen calls cached: {len(entries)} ({retries} retries after invalid JSON). Fallbacks to the no-LLM "
            f"mode in the LLM run: {fallbacks} of {len(res)}.",
            f"- Time per first call: mean {metrics.mean(first):.1f} s, max {max(first):.1f} s "
            f"(Ollama alone, MLX runner, 16 GB M-series Mac)." if first else ""]


# --- retrieval -------------------------------------------------------------------------------------

def _profile_runs(parsed: dict[str, dict[str, ParseResult]], statuses) -> dict[str, dict]:
    """{run name: {topic: (queries, filters, negated)}}"""
    variants = [("LLM", "sentences", "none"), ("LLM", "fields", "none"), ("LLM", "both", "none"),
                ("LLM", "both", "rule"), ("LLM", "sentences", "rule"), ("LLM", "sentences", "llm"), ("LLM −glossary", "sentences", "none"),
                ("No LLM", "sentences", "none"), ("No LLM", "sentences", "rule"), ("No LLM −glossary", "sentences", "none")]
    runs = {}
    for config, extra, neg in variants:
        name = f"{config} · {extra}" + ("" if neg == "none" else f" · negation {neg}")
        runs[name] = {t: (profile_queries(r.profile, extra=extra, negation=neg),
                          Filters(age=r.profile.age, sex=r.profile.sex, statuses=statuses), r.profile.negated)
                      for t, r in parsed[config].items()}
    return runs


def retrieval(parsed, texts: dict[str, str], index: SearchIndex, qrels, statuses, log=print) -> dict[str, dict]:
    results = {
        "B step 3 (plain Qwen translation)": run(RunSpec("B step 3", greek=True, translator=f"ollama:{DEFAULT_LLM}",
                                                         filters=True, multi=True), index, texts, qrels, log, statuses),
        "C step 3 (Opus-MT)": run(RunSpec("C step 3", greek=True, translator="opus-mt", filters=True, multi=True),
                                  index, texts, qrels, log, statuses),
    }
    for name, topics in _profile_runs(parsed, statuses).items():
        results[name] = run_queries(name, index, topics, qrels, log)
    return results


def judged_share(results: dict[str, dict], qrels) -> list[str]:
    lines = ["", "Share of the top 10 that was judged (unjudged counts as not relevant):", ""]
    for name, per in results.items():
        top = [(t, d) for t, r in per.items() for d in r["ranked"][:10]]
        share = sum(d in qrels.get(t, {}) for t, d in top) / len(top) if top else float("nan")
        lines.append(f"- {name}: {share:.0%}")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser(description="Step 4 eval: parser field accuracy and retrieval")
    ap.add_argument("--fields-only", action="store_true")
    ap.add_argument("--model", default=DEFAULT_LLM)
    ap.add_argument("--pool", action="store_true",
                    help="add the parser runs' top 10 on the Greek queries to evals/greek_judgments.md for grading")
    a = ap.parse_args()

    gold = load_gold()
    queries = load_queries()
    trec_el = load_greek(include_drafts=False)
    texts = {**{q: v["el"] for q, v in queries.items()}, **trec_el}
    texts = {t: x for t, x in texts.items() if t in gold}
    for t, g in gold.items():  # the label file's query type wins (patient / clinician / trec)
        g["set"] = queries[t]["type"] if t in queries else "trec"
    print(f"[parse-eval] {len(texts)} labelled descriptions ({len(queries)} Greek queries, {len(trec_el)} TREC)")

    llm, opus = CachedLLM(a.model), CachedOpus()
    parsed = {c: parse_all(texts, c, llm, opus) for c in ("LLM", "LLM −glossary")}
    llm.unload()
    parsed |= {c: parse_all(texts, c, llm, opus) for c in ("No LLM", "No LLM −glossary")}

    stamp = time.strftime("%Y-%m-%d")
    lines = [f"# Parser eval: field accuracy — {time.strftime('%Y-%m-%d %H:%M')}", "",
             f"Model {a.model}, prompt v{PROMPT_VERSION}. Labels: evals/profiles_gold.md (native-speaker reviewed). "
             "Cells: correct/labelled for age, sex, region, stage, ECOG, prior lines; precision / recall for lists "
             "(word-overlap matching). 'Invented age·sex': a value where the text states none."]
    lines += field_table(parsed, gold)
    lines += ["", "## Negation: LLM vs rule-based detector"] + negation_table(parsed, gold)
    lines += ["", "## LLM reliability"] + reliability(parsed, llm)
    path = REPORT_DIR / f"{stamp}-parse-fields.md"
    path.write_text("\n".join(lines) + "\n")
    print("\n".join(lines) + f"\n→ {path}")
    if a.fields_only:
        return

    trec_ids = [t for t in texts if gold[t]["set"] == "trec"]
    trec_parsed = {c: {t: per[t] for t in trec_ids} for c, per in parsed.items()}
    res = retrieval(trec_parsed, {t: texts[t] for t in trec_ids}, SearchIndex(INDEX_DIR), load_qrels(), ALL_STATUSES)
    note = (f"125 Greek TREC topics, parsed by the step-4 parser, against the judged TREC corpus. Every run uses "
            "age/sex filters (from the original Greek) + multi-query. 'sentences' = translation + each sentence "
            "(as in step 3); 'fields' = translation + each condition and biomarker; 'both' = all of them.")
    print(report(res, {}, next(iter(res)), REPORT_DIR / f"{stamp}-parse-trec.md", note))

    q_ids = [t for t in texts if t in queries]
    q_parsed = {c: {t: per[t] for t in q_ids} for c, per in parsed.items()}
    q_qrels = load_judgments()
    res = retrieval(q_parsed, {t: texts[t] for t in q_ids}, SearchIndex(), q_qrels, OPEN_STATUSES)
    note = ("31 hand-written Greek queries against the real Greek index (open trials), graded by a native speaker. "
            "The judging pool holds the top 10 of the step-3 runs and of the step-4 parser runs (prompt v2, pooled with "
            "--pool); unjudged results count as not relevant (see judged share).")
    if a.pool:
        pool(results={k: v for k, v in res.items() if "step 3" not in k})
    path = REPORT_DIR / f"{stamp}-parse-queries.md"
    out = report(res, {}, next(iter(res)), path, note)
    extra = "\n".join(judged_share(res, q_qrels)) + "\n"
    path.write_text(out + extra)
    print(out + extra)


if __name__ == "__main__":
    main()
