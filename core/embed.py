"""MedCPT encoders (NCBI): a query encoder for patient text and an article encoder for trial text.

Models are pinned to exact Hugging Face revisions (DESIGN §8: model files come from pinned sources).
Similarity is the dot product of CLS embeddings, as in the MedCPT paper.
"""

from __future__ import annotations

from functools import cached_property

import numpy as np

QUERY_MODEL = "ncbi/MedCPT-Query-Encoder"
QUERY_REVISION = "d83a36cc6b8e3a5c5e9d9d6ba156808c1643dcbc"
ARTICLE_MODEL = "ncbi/MedCPT-Article-Encoder"
ARTICLE_REVISION = "d05a736da4bb84ee4057b7f7999485be6ed85465"
DIM = 768
ARTICLE_MAX_TOKENS = 512
QUERY_MAX_TOKENS = 512  # MedCPT was trained on short queries (≤64); long descriptions are why we multi-query


def _device():
    import torch

    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


class _Encoder:
    def __init__(self, name: str, revision: str, max_tokens: int):
        self.name, self.revision, self.max_tokens = name, revision, max_tokens

    @cached_property
    def tokenizer(self):
        from transformers import AutoTokenizer

        return AutoTokenizer.from_pretrained(self.name, revision=self.revision)

    @cached_property
    def model(self):
        import torch
        from transformers import AutoModel

        model = AutoModel.from_pretrained(self.name, revision=self.revision).to(_device())
        model.eval()
        torch.set_grad_enabled(False)
        return model

    def _encode(self, batch_inputs, batch_size: int) -> np.ndarray:
        import torch

        out = []
        for i in range(0, len(batch_inputs), batch_size):
            chunk = batch_inputs[i:i + batch_size]
            enc = self.tokenizer(*zip(*chunk) if isinstance(chunk[0], tuple) else (chunk,), truncation=True,
                                 padding=True, max_length=self.max_tokens, return_tensors="pt")
            enc = {k: v.to(self.model.device) for k, v in enc.items()}
            with torch.inference_mode():
                cls = self.model(**enc).last_hidden_state[:, 0, :]
            out.append(cls.float().cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0, DIM), dtype=np.float32)


class QueryEncoder(_Encoder):
    def __init__(self):
        super().__init__(QUERY_MODEL, QUERY_REVISION, QUERY_MAX_TOKENS)

    def encode(self, queries: list[str], batch_size: int = 32) -> np.ndarray:
        return self._encode(list(queries), batch_size)


class ArticleEncoder(_Encoder):
    def __init__(self):
        super().__init__(ARTICLE_MODEL, ARTICLE_REVISION, ARTICLE_MAX_TOKENS)

    def encode(self, pairs: list[tuple[str, str]], batch_size: int = 16) -> np.ndarray:
        """pairs = [(title, text), ...], encoded as a sentence pair like MedCPT's [title, abstract]."""
        return self._encode([(t or "", x or "") for t, x in pairs], batch_size)

    def count_tokens(self, text: str) -> int:
        return len(self.tokenizer(text, add_special_tokens=False)["input_ids"])


def quantize(vectors: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-vector symmetric int8: v ≈ q * scale. Dot products: q_query · v ≈ (q_query · q) * scale."""
    scales = np.abs(vectors).max(axis=1) / 127.0
    scales[scales == 0] = 1.0
    q = np.clip(np.rint(vectors / scales[:, None]), -127, 127).astype(np.int8)
    return q, scales.astype(np.float32)
