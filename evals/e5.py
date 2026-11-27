"""Run D: multilingual-e5 vectors, searched with the untranslated Greek description (the alternative we rejected).

  uv run python -m evals.e5      # embed the eval corpus with e5 (same chunks as the MedCPT index), ~1.5 h

Uses exactly the chunks of data/evals/index/ so the only difference from run A-dense is the embedding model.
Vectors are float32, L2-normalized (e5 convention: mean pooling, "query: " / "passage: " prefixes).
"""

from __future__ import annotations

import json
import sqlite3
from functools import cached_property

import numpy as np

from core import embed
from index.build import make_chunks

from .trec import DB_PATH, EVAL_DIR, INDEX_DIR

E5_MODEL = "intfloat/multilingual-e5-base"  # MIT
E5_REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"
E5_DIR = EVAL_DIR / "index_e5"


class E5:
    @cached_property
    def tokenizer(self):
        from transformers import AutoTokenizer

        return AutoTokenizer.from_pretrained(E5_MODEL, revision=E5_REVISION)

    @cached_property
    def model(self):
        import torch
        from transformers import AutoModel

        m = AutoModel.from_pretrained(E5_MODEL, revision=E5_REVISION).to(embed._device()).eval()
        torch.set_grad_enabled(False)
        return m

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        import torch

        out = []
        for i in range(0, len(texts), batch_size):
            enc = self.tokenizer(texts[i:i + batch_size], truncation=True, max_length=512, padding=True,
                                 return_tensors="pt").to(self.model.device)
            with torch.inference_mode():
                h = self.model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).to(h.dtype)
            v = (h * mask).sum(1) / mask.sum(1)
            out.append(torch.nn.functional.normalize(v, dim=-1).float().cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0, 768), np.float32)


def build(log=print) -> None:
    """Embed every chunk of the MedCPT eval index with e5, in the same order."""
    chunk_map = json.loads((INDEX_DIR / "all" / "chunks.json").read_text())
    conn = sqlite3.connect(DB_PATH)
    trials = [json.loads(r) for (r,) in conn.execute("SELECT record_json FROM trials ORDER BY trial_id")]
    count = embed.ArticleEncoder().count_tokens  # chunk boundaries are defined with MedCPT's tokenizer
    texts = [f"passage: {title}. {body}" for t in trials for _, title, body in make_chunks(t, count)]
    if len(texts) != len(chunk_map):
        raise SystemExit(f"chunk count mismatch ({len(texts)} vs {len(chunk_map)}): rebuild data/evals/index first")
    E5_DIR.mkdir(parents=True, exist_ok=True)
    path = E5_DIR / "vectors.f32"
    done = path.stat().st_size // (768 * 4) if path.exists() else 0  # resumable
    e5 = E5()
    with path.open("ab") as f:
        step = 512
        for s in range(done, len(texts), step):
            e5.encode(texts[s:s + step]).astype(np.float32).tofile(f)
            f.flush()
            log(f"[e5] embedded {min(s + step, len(texts))}/{len(texts)}")
    (E5_DIR / "info.json").write_text(json.dumps({"model": E5_MODEL, "revision": E5_REVISION, "chunks": len(texts)}))


class E5Index:
    """Dense-only search over the e5 vectors: max-sim over each trial's chunks."""

    def __init__(self, n_trials: int, chunk_trial: np.ndarray):
        self.vectors = np.fromfile(E5_DIR / "vectors.f32", dtype=np.float32).reshape(-1, 768)
        self.chunk_trial = chunk_trial
        self.n_trials = n_trials
        self.e5 = E5()

    def rank(self, queries: list[str], n: int = 100) -> list[list[int]]:
        qv = self.e5.encode([f"query: {q}" for q in queries])
        out = []
        for row in qv @ self.vectors.T:
            best = np.full(self.n_trials, -np.inf, dtype=np.float32)
            np.maximum.at(best, self.chunk_trial, row)
            out.append(list(np.argsort(-best)[:n]))
        return out


def main() -> None:
    build()


if __name__ == "__main__":
    main()
