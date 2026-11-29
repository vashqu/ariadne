"""Hybrid search: hard filters → BM25 + MedCPT vectors per query → Reciprocal Rank Fusion.

  uv run python -m core.search "62yo woman, HER2-negative breast cancer, no brain metastases" --age 62 --sex female

This is information retrieval over public registries, not an eligibility determination (DESIGN §7):
results carry neutral notices ("term mentioned in exclusion criteria — verify with trial text").
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import text
from .bm25 import BM25Shards

INDEX_DIR = Path(__file__).resolve().parent.parent / "data" / "index"
RRF_K = 60
COMMON_IDF = 1.2  # idf below this = the word is in more than ~30% of trials (BM25 idf, log(1 + (N - df + .5) / (df + .5)))
STALE_DAYS = 30
OPEN_STATUSES = ("recruiting", "not_yet_recruiting")


@dataclass
class Filters:
    age: float | None = None
    sex: str | None = None  # "male" | "female"
    statuses: tuple[str, ...] = OPEN_STATUSES
    regions: list[str] | None = None
    phases: list[str] | None = None  # "early_1", "1", "2", "3", "4"
    healthy_volunteer: bool | None = None


@dataclass
class Notice:
    kind: str  # "exclusion_mention" | "inclusion_mentions_negated"
    term: str
    criterion: str


@dataclass
class Result:
    trial: dict
    score: float
    bm25_rank: int | None
    dense_rank: int | None
    best_chunk: str | None
    matched_terms: list[str]
    flags: list[str]
    notices: list[Notice] = field(default_factory=list)


@dataclass
class SearchResponse:
    results: list[Result]
    total_candidates: int
    data_last_updated: str | None
    data_stale: bool
    negated: list[str]


# --- filters ------------------------------------------------------------------------------------

def check_filters(t: dict, f: Filters) -> tuple[bool, list[str]]:
    """Fail-open: missing data never removes a trial; it adds a flag instead (DESIGN §3.1)."""
    flags: list[str] = []
    if t["status_tag"] not in f.statuses:
        return False, flags
    if t.get("status_conflict"):
        flags.append("status_conflict")

    lo, hi = t.get("min_age_years"), t.get("max_age_years")
    if f.age is not None:
        if lo is not None and f.age < lo:
            return False, flags
        if hi is not None and f.age > hi:
            return False, flags
    if lo is None and hi is None:
        flags.append("age_unspecified")
    if t.get("age_is_approximate"):
        flags.append("age_approximate")

    if f.sex and t.get("sex", "all") not in ("all", f.sex):
        return False, flags

    if f.regions:
        site_regions = {r for s in t.get("sites_gr", []) for r in s.get("regions") or ["unknown"]}
        if not site_regions:
            flags.append("region_unknown")
        elif not site_regions & set(f.regions):
            if "unknown" in site_regions:
                flags.append("region_unknown")
            else:
                return False, flags

    phases = t.get("phase", [])
    if f.phases:
        if t.get("study_type") == "OBSERVATIONAL" or phases == ["na"]:
            return False, flags  # phase does not apply to these studies
        if not phases:
            flags.append("phase_unspecified")
        elif not set(phases) & set(f.phases):
            return False, flags

    if f.healthy_volunteer:
        hv = t.get("healthy_volunteers")
        if hv is False:
            return False, flags
        if hv is None:
            flags.append("healthy_volunteers_unspecified")
    return True, flags


# --- index --------------------------------------------------------------------------------------

class Shard:
    def __init__(self, path: Path, dim: int):
        self.trials: list[dict] = json.loads((path / "trials.json").read_text())
        self.chunks: list[list] = json.loads((path / "chunks.json").read_text())
        self.bm25: dict = json.loads((path / "bm25.json").read_text())
        self.vectors = np.fromfile(path / "vectors.i8", dtype=np.int8).reshape(-1, dim)
        self.scales = np.fromfile(path / "scales.f32", dtype=np.float32)
        float_path = path / "vectors.f32"
        self.vectors_f32 = np.fromfile(float_path, dtype=np.float32).reshape(-1, dim) if float_path.exists() else None
        self.chunk_trial = np.asarray([c[0] for c in self.chunks], dtype=np.int64)
        self._vectors_as_f32: np.ndarray | None = None

    def chunk_scores(self, qvecs: np.ndarray, use_float: bool = False) -> np.ndarray:
        """(n_queries, n_chunks) dot products."""
        if use_float and self.vectors_f32 is not None:
            return qvecs @ self.vectors_f32.T
        if self._vectors_as_f32 is None:  # int8 values as float32, converted once (BLAS has no int8 matmul)
            self._vectors_as_f32 = self.vectors.astype(np.float32)
        return (qvecs @ self._vectors_as_f32.T) * self.scales[None, :]


class SearchIndex:
    def __init__(self, index_dir: Path = INDEX_DIR):
        self.dir = index_dir
        self.manifest = json.loads((index_dir / "manifest.json").read_text())
        self.dim = self.manifest["embedding"]["dim"]
        self._shards: dict[str, Shard] = {}
        self._by_id: dict[str, dict[str, dict]] = {}
        self._encoder = None

    def shard(self, name: str) -> Shard:
        if name not in self._shards:
            self._shards[name] = Shard(self.dir / name, self.dim)
        return self._shards[name]

    def shards_for(self, statuses: tuple[str, ...]) -> list[str]:
        return [n for n, s in self.manifest["shards"].items() if set(s["statuses"]) & set(statuses)]

    @property
    def encoder(self):
        if self._encoder is None:
            from .embed import QueryEncoder

            self._encoder = QueryEncoder()
        return self._encoder

    def trial(self, trial_id: str) -> dict | None:
        """One trial record by id, open shard first (the closed one is only loaded when needed)."""
        for name in sorted(self.manifest["shards"], key=lambda n: n != "open"):
            if name not in self._by_id:
                self._by_id[name] = {t["trial_id"]: t for t in self.shard(name).trials}
            if trial_id in self._by_id[name]:
                return self._by_id[name][trial_id]
        return None

    def data_freshness(self, today: dt.date | None = None) -> tuple[str | None, bool]:
        dates = [d for d in self.manifest.get("data_fetched_at", {}).values() if d]
        if not dates:
            return None, True
        oldest = min(dates)[:10]
        age = ((today or dt.date.today()) - dt.date.fromisoformat(oldest)).days
        return oldest, age > STALE_DAYS

    # --- search ---------------------------------------------------------------------------------

    def search(self, queries: list[str], filters: Filters | None = None, k: int = 100, n: int = 20,
               negated: list[str] | None = None, warn_terms: list[str] | None = None,
               use_bm25: bool = True, use_dense: bool = True, use_float: bool = False,
               qvecs: np.ndarray | None = None, explain: bool = True) -> SearchResponse:
        """`explain=False` skips matched terms and notices (used by the eval harness for speed)."""
        filters = filters or Filters()
        queries = [q for q in (q.strip() for q in queries) if q]
        negated = negated or []
        names = self.shards_for(filters.statuses)
        shards = [self.shard(s) for s in names]

        # Candidates after hard filters, as (shard index, trial index).
        cand_mask, flags = [], {}
        for si, sh in enumerate(shards):
            mask = np.zeros(len(sh.trials), dtype=bool)
            for ti, t in enumerate(sh.trials):
                ok, fl = check_filters(t, filters)
                mask[ti] = ok
                if ok:
                    flags[(si, ti)] = fl
            cand_mask.append(mask)
        total = sum(int(m.sum()) for m in cand_mask)

        fused: dict[tuple[int, int], float] = {}
        best_bm25: dict[tuple[int, int], int] = {}
        best_dense: dict[tuple[int, int], int] = {}
        best_chunk: dict[tuple[int, int], tuple[float, str]] = {}

        def add_ranking(ranked: list[tuple[int, int]], best: dict):
            for rank, key in enumerate(ranked[:k], start=1):
                fused[key] = fused.get(key, 0.0) + 1.0 / (RRF_K + rank)
                best[key] = min(best.get(key, rank), rank)

        if use_bm25 and queries:
            bm = BM25Shards([sh.bm25 for sh in shards])
            for q in queries:
                per_shard = bm.scores(text.tokenize(q))
                scored = [(float(s[ti]), (si, int(ti))) for si, s in enumerate(per_shard)
                          for ti in np.nonzero((s > 0) & cand_mask[si])[0]]
                scored.sort(key=lambda x: -x[0])
                add_ranking([key for _, key in scored], best_bm25)

        if use_dense and queries:
            if qvecs is None:
                qvecs = self.encoder.encode(queries)
            for qi in range(len(queries)):
                scored = []
                for si, sh in enumerate(shards):
                    cs = sh.chunk_scores(qvecs[qi:qi + 1], use_float)[0]
                    trial_best = np.full(len(sh.trials), -np.inf, dtype=np.float32)
                    np.maximum.at(trial_best, sh.chunk_trial, cs)  # max-sim over a trial's chunks
                    for ti in np.nonzero(cand_mask[si])[0]:
                        scored.append((float(trial_best[ti]), (si, int(ti))))
                    # remember which chunk matched best, for the explanation
                    for ci in np.argsort(-cs)[: k * 3]:
                        key = (si, int(sh.chunk_trial[ci]))
                        if key not in best_chunk or cs[ci] > best_chunk[key][0]:
                            best_chunk[key] = (float(cs[ci]), sh.chunks[ci][1])
                scored.sort(key=lambda x: -x[0])
                add_ranking([key for _, key in scored], best_dense)

        top = sorted(fused.items(), key=lambda x: -x[1])[:n]
        idf = BM25Shards([sh.bm25 for sh in shards]).idf if explain else None
        common = (lambda tok: idf(tok) < COMMON_IDF) if idf else None
        warn_terms = warn_terms if warn_terms is not None else default_warn_terms(queries)
        results = []
        for (si, ti), score in top:
            t = shards[si].trials[ti]
            results.append(Result(
                trial=t,
                score=round(score, 5),
                bm25_rank=best_bm25.get((si, ti)),
                dense_rank=best_dense.get((si, ti)),
                best_chunk=best_chunk.get((si, ti), (0, None))[1],
                matched_terms=matched_terms(queries, t, common) if explain else [],
                flags=flags[(si, ti)],
                notices=notices(t, warn_terms, negated) if explain else [],
            ))
        last, stale = self.data_freshness()
        return SearchResponse(results, total, last, stale, negated)


# --- explanations -------------------------------------------------------------------------------

_trial_token_cache: dict[str, set[str]] = {}


def _trial_tokens(t: dict) -> set[str]:
    tid = t["trial_id"]
    if tid not in _trial_token_cache:
        from index.build import bm25_tokens

        _trial_token_cache[tid] = set(bm25_tokens(t))
    return _trial_token_cache[tid]


def matched_terms(queries: list[str], t: dict, common=None) -> list[str]:
    """Query words (as the user wrote them) whose normalized form occurs in the trial's indexed text. Single letters
    and words found in most trials ("patient", "study"; `common(token)`) are left out: they explain nothing."""
    doc = _trial_tokens(t)
    seen, out = set(), []
    for q in queries:
        for word in re.findall(r"[^\W_]+(?:[-+/][^\W_]+)*[-+]?", q):
            toks = text.tokenize(word)
            if len(word) < 2 or not toks or (common and all(common(tok) for tok in toks)):
                continue
            if all(tok in doc for tok in toks) and word.lower() not in seen:
                seen.add(word.lower())
                out.append(word)
    return out


def default_warn_terms(queries: list[str]) -> list[str]:
    """Without structured terms (step 4), use comma/semicolon-separated phrases of the queries."""
    terms = []
    for q in queries:
        terms += [p.strip() for p in re.split(r"[,;.\n]", q) if p.strip()]
    return list(dict.fromkeys(terms))


def notices(t: dict, warn_terms: list[str], negated: list[str]) -> list[Notice]:
    """Neutral, non-blocking notices. Negated findings never trigger exclusion notices."""
    out: list[Notice] = []
    negated_tokens = [set(text.tokenize(x)) for x in negated]
    exclusion = [(c, text.tokenize(c)) for c in t.get("exclusion_en", []) + t.get("exclusion_el", [])]
    inclusion = [(c, text.tokenize(c)) for c in t.get("inclusion_en", []) + t.get("inclusion_el", [])]

    # A trial's own condition (title, conditions) in its exclusion criteria is not worth a notice:
    # "breast cancer" in a breast-cancer trial's exclusions is usually "other cancers than breast cancer".
    own = set(text.tokenize(" ".join([t.get("brief_title_en") or "", t.get("title_en") or "", *t.get("conditions_en", [])])))
    candidates = []
    for term in warn_terms:
        toks = text.tokenize(term)
        candidates.append((term, toks))
        # Biomarker statuses are checked on their own too: "HR+/HER2- breast cancer" → "her2neg".
        if len(toks) > 1:
            for word in re.findall(r"[^\W_]+(?:[-+/][^\W_]+)*[-+]?", term):  # show the user's own word
                wt = text.tokenize(word)
                candidates += [(word, [tok]) for tok in wt if tok in text.BIOMARKER_TOKENS]
    for term, toks in candidates:
        if not toks or any(set(toks) <= neg for neg in negated_tokens) or set(toks) <= own:
            continue
        for crit, ctoks in exclusion:
            if text.contains_phrase(ctoks, toks):
                out.append(Notice("exclusion_mention", term, crit))
                break
    for term, toks in zip(negated, (text.tokenize(x) for x in negated)):
        for crit, ctoks in inclusion:
            if toks and text.contains_phrase(ctoks, toks):
                out.append(Notice("inclusion_mentions_negated", term, crit))
                break
    return out


# --- CLI ----------------------------------------------------------------------------------------

def main() -> None:
    from .negation import detect

    ap = argparse.ArgumentParser(description="Search Greek clinical trials (information retrieval, not medical advice)")
    ap.add_argument("description", help="patient description, Greek or English (Greek needs --parse)")
    ap.add_argument("--parse", action="store_true", help="parse first (translation + fields): Qwen, or --no-llm")
    ap.add_argument("--no-llm", action="store_true", help="with --parse: Opus-MT + rules instead of Qwen")
    ap.add_argument("--term", action="append", default=[], help="extra key term query (repeatable)")
    ap.add_argument("--age", type=float)
    ap.add_argument("--sex", choices=["male", "female"])
    ap.add_argument("--region", action="append", help="region id, e.g. attica, central_macedonia (repeatable)")
    ap.add_argument("--phase", action="append", help="1, 2, 3, 4, early_1 (repeatable)")
    ap.add_argument("--include-closed", action="store_true")
    ap.add_argument("--no-negation", action="store_true", help="don't strip negated findings from the query")
    ap.add_argument("-k", type=int, default=100, help="candidates per ranking")
    ap.add_argument("-n", type=int, default=10, help="results shown")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    statuses = OPEN_STATUSES + (("closed",) if a.include_closed else ())
    if a.parse:
        from .parse import parse, profile_queries

        r = parse(a.description, use_llm=not a.no_llm)
        p = r.profile
        for note in r.notes:
            print(f"note: {note}")
        print(f"Parsed ({r.mode}): " + json.dumps({k: v for k, v in p.model_dump().items() if v not in (None, [], "")},
                                                 ensure_ascii=False))
        queries = profile_queries(p, negation="none" if a.no_negation else "rule") + a.term
        negated = [] if a.no_negation else p.negated
        positive = queries[0]
        f = Filters(age=a.age if a.age is not None else p.age, sex=a.sex or p.sex, statuses=statuses,
                    regions=a.region or ([p.region] if p.region else None), phases=a.phase)
        neg = None
    else:
        neg = detect(a.description) if not a.no_negation else None
        positive = neg.positive_text if neg else a.description
        queries, negated = [positive] + a.term, neg.negated if neg else []
        f = Filters(age=a.age, sex=a.sex, statuses=statuses, regions=a.region, phases=a.phase)
    resp = SearchIndex().search(queries, f, k=a.k, n=a.n, negated=negated,
                                warn_terms=default_warn_terms([positive]) + a.term)
    if a.json:
        print(json.dumps(asdict(resp), ensure_ascii=False, indent=1, default=str))
        return
    print(f"Query: {positive!r}" + (f"   negated: {negated}" if negated else ""))
    print(f"{resp.total_candidates} trials pass the filters · data last updated {resp.data_last_updated}"
          + ("  ⚠ data older than 30 days" if resp.data_stale else ""))
    for i, r in enumerate(resp.results, 1):
        t = r.trial
        print(f"\n{i:2}. [{t['status_tag']}] {t['trial_id']}  {t.get('brief_title_en') or t.get('title_en')}")
        print(f"    RRF {r.score}  bm25#{r.bm25_rank}  vector#{r.dense_rank} ({r.best_chunk})  matches: {', '.join(r.matched_terms) or '-'}")
        regions = sorted({x for s in t.get('sites_gr', []) for x in s.get('regions', [])})
        print(f"    phase {','.join(t.get('phase', [])) or '-'} · age {t.get('min_age_years')}–{t.get('max_age_years')} · regions {', '.join(regions)}")
        if r.flags:
            print(f"    flags: {', '.join(r.flags)}")
        for nt in r.notices:
            label = "Term mentioned in exclusion criteria" if nt.kind == "exclusion_mention" else "Negated finding mentioned in inclusion criteria"
            print(f"    ⚠ {label}: {nt.term!r} — verify with trial text: \"{nt.criterion[:110]}\"")


if __name__ == "__main__":
    main()
