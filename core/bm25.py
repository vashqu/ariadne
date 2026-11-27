"""BM25 over a compact, portable JSON index (one per shard).

Format (bm25.json):
  {"v": 1, "k1": 1.2, "b": 0.75, "dl": [doc lengths], "t": {"term": [doc0, tf0, doc1, tf1, ...]}}

IDF is computed at query time from all loaded shards together (N = total docs, df = summed postings), so
scores are comparable when open and closed trials are searched together.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

K1, B = 1.2, 0.75


def build(docs: list[list[str]]) -> dict:
    postings: dict[str, list[int]] = {}
    for d, tokens in enumerate(docs):
        for term, tf in Counter(tokens).items():
            postings.setdefault(term, []).extend((d, tf))
    return {"v": 1, "k1": K1, "b": B, "dl": [len(t) for t in docs], "t": postings}


class BM25Shards:
    """Search several shard indexes as if they were one corpus."""

    def __init__(self, shards: list[dict]):
        self.shards = shards
        self.dl = [np.asarray(s["dl"], dtype=np.float32) for s in shards]
        self.n_docs = sum(len(d) for d in self.dl)
        total_len = sum(float(d.sum()) for d in self.dl)
        self.avgdl = total_len / self.n_docs if self.n_docs else 1.0

    def idf(self, term: str) -> float:
        df = sum(len(s["t"].get(term, ())) // 2 for s in self.shards)
        if df == 0:
            return 0.0
        return math.log(1 + (self.n_docs - df + 0.5) / (df + 0.5))

    def scores(self, query_tokens: list[str]) -> list[np.ndarray]:
        """One score array per shard (aligned with that shard's trials)."""
        out = [np.zeros(len(d), dtype=np.float32) for d in self.dl]
        for term in dict.fromkeys(query_tokens):  # unique, order kept
            idf = self.idf(term)
            if idf == 0.0:
                continue
            for s, shard in enumerate(self.shards):
                post = shard["t"].get(term)
                if not post:
                    continue
                docs = np.asarray(post[0::2], dtype=np.int64)
                tf = np.asarray(post[1::2], dtype=np.float32)
                norm = K1 * (1 - B + B * self.dl[s][docs] / self.avgdl)
                out[s][docs] += idf * tf * (K1 + 1) / (tf + norm)
        return out
