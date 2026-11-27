"""Retrieval and translation metrics.

Relevance grades (TREC Clinical Trials): 2 = eligible, 1 = excluded (relevant topic but patient excluded),
0 = not relevant. nDCG uses the grades as gains, as in the official TREC evaluation. P@10 and Recall@100 count
only eligible trials, since that is what a patient is looking for.
"""

from __future__ import annotations

import math
import random

from core import text


def ndcg(ranked: list[str], judged: dict[str, int], k: int = 10) -> float:
    dcg = sum(judged.get(d, 0) / math.log2(i + 2) for i, d in enumerate(ranked[:k]))
    ideal = sorted(judged.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def precision(ranked: list[str], judged: dict[str, int], k: int = 10, grade: int = 2) -> float:
    return sum(judged.get(d, 0) >= grade for d in ranked[:k]) / k


def recall(ranked: list[str], judged: dict[str, int], k: int = 100, grade: int = 2) -> float | None:
    relevant = {d for d, g in judged.items() if g >= grade}
    if not relevant:
        return None  # topic has no eligible trials: excluded from the recall average
    return len(relevant & set(ranked[:k])) / len(relevant)


def score_topic(ranked: list[str], judged: dict[str, int]) -> dict[str, float | None]:
    return {"ndcg@10": ndcg(ranked, judged), "p@10": precision(ranked, judged), "recall@100": recall(ranked, judged)}


def mean(values) -> float:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else float("nan")


def paired_bootstrap(a: list[float], b: list[float], n: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean of (b - a) over topics with a 95% bootstrap interval. If the interval excludes 0, the gap is real."""
    diffs = [y - x for x, y in zip(a, b) if x is not None and y is not None]
    if not diffs:
        return float("nan"), float("nan"), float("nan")
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(n))
    return sum(diffs) / len(diffs), means[int(0.025 * n)], means[int(0.975 * n) - 1]


# --- translation ------------------------------------------------------------------------------

def chrf(hypothesis: str, reference: str, n: int = 6, beta: float = 2.0) -> float:
    """chrF (Popović 2015), character n-grams up to 6, recall weighted twice. 0–100. Matches sacreBLEU's
    default chrF without word n-grams (whitespace removed)."""
    hyp, ref = "".join(hypothesis.split()), "".join(reference.split())
    precisions, recalls = [], []
    for order in range(1, n + 1):
        h = _ngrams(hyp, order)
        r = _ngrams(ref, order)
        if not h or not r:
            continue
        overlap = sum(min(c, r.get(g, 0)) for g, c in h.items())
        precisions.append(overlap / sum(h.values()))
        recalls.append(overlap / sum(r.values()))
    if not precisions:
        return 0.0
    p, r = sum(precisions) / len(precisions), sum(recalls) / len(recalls)
    if p + r == 0:
        return 0.0
    return 100 * (1 + beta**2) * p * r / (beta**2 * p + r)


def _ngrams(s: str, order: int) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in range(len(s) - order + 1):
        g = s[i:i + order]
        out[g] = out.get(g, 0) + 1
    return out


def key_terms(original: str, idf, top: int = 10) -> list[str]:
    """The `top` rarest corpus terms of the original English topic: a proxy for its medical terms."""
    toks = {t for t in text.tokenize(original) if not t.isdigit() and len(t) > 2}
    scored = sorted(((idf(t), t) for t in toks), reverse=True)
    return [t for s, t in scored[:top] if s > 0]


def term_preservation(translation: str, terms: list[str]) -> float | None:
    """Share of the original's key terms that survive the Greek → English round trip."""
    if not terms:
        return None
    got = set(text.tokenize(translation))
    return sum(t in got for t in terms) / len(terms)
