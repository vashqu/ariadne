"""Local Greek → English translation: Opus-MT (no LLM) and Qwen via Ollama. Nothing leaves the machine.

Ollama runs on localhost; Opus-MT runs through transformers.
"""

from __future__ import annotations

import re
from functools import cached_property

import httpx

OPUS_MT = "Helsinki-NLP/opus-mt-tc-big-el-en"  # CC-BY-4.0
OPUS_MT_REVISION = "a69108562775c6727edf3540346f9d8900b73634"
OLLAMA_URL = "http://localhost:11434/api/chat"
DEFAULT_LLM = "qwen3.5:4b"

_MAX_WORDS = 40  # Marian drops the tail of long inputs (seen on long medical-history lists)


class OllamaUnavailable(RuntimeError):
    """Ollama isn't running, the model isn't installed, or it timed out."""


def split_sentences(text: str) -> list[str]:
    out = []
    for s in re.split(r"(?<=[.;!?··])\s+", text.strip()):
        if len(s.split()) <= _MAX_WORDS:
            out.append(s)
            continue
        part: list[str] = []
        for piece in re.split(r"(?<=,)\s+", s):  # long lists: translate a few items at a time
            if part and len(" ".join(part + [piece]).split()) > _MAX_WORDS:
                out.append(" ".join(part))
                part = []
            part.append(piece)
        if part:
            out.append(" ".join(part))
    return [s for s in out if s]


class OpusMT:
    name = "opus-mt"

    @cached_property
    def _model(self):
        from transformers import MarianMTModel, MarianTokenizer

        from .embed import _device

        tok = MarianTokenizer.from_pretrained(OPUS_MT, revision=OPUS_MT_REVISION)
        model = MarianMTModel.from_pretrained(OPUS_MT, revision=OPUS_MT_REVISION)
        # transformers 5 loads this checkpoint's stale lm_head instead of tying it to the embeddings, which
        # produces gibberish. Re-tie it explicitly (verified: correct translations afterwards).
        model.lm_head.weight = model.model.decoder.embed_tokens.weight
        return tok, model.to(_device()).eval()

    def translate(self, text: str) -> str:
        import torch

        tok, model = self._model
        sentences = split_sentences(text)  # Marian models are trained on sentences, not paragraphs
        out = []
        for i in range(0, len(sentences), 16):
            enc = tok(sentences[i:i + 16], return_tensors="pt", padding=True, truncation=True,
                      max_length=512).to(model.device)
            with torch.inference_mode():
                gen = model.generate(**enc, num_beams=4, max_new_tokens=512)
            out += tok.batch_decode(gen, skip_special_tokens=True)
        return " ".join(out)


_NO_STRUCTURED: set[str] = set()  # models whose runner can't force JSON (Ollama's MLX runner: HTTP 501)


def ollama_chat(model: str, system: str, user: str, schema: dict | None = None, timeout: float = 300,
                messages: list[dict] | None = None) -> str:
    """One chat turn, deterministic (temperature 0, fixed seed, thinking off).

    `schema` is sent as `format=` to force JSON where the runner supports it. Ollama's MLX runner (Apple silicon,
    e.g. qwen3.5:4b in nvfp4) answers 501 "structured output is unavailable"; then the request is repeated without
    it and the caller validates the JSON itself. `messages` are extra turns after the user message (for a retry)."""
    body = {"model": model, "stream": False, "think": False, "options": {"temperature": 0, "seed": 0},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}, *(messages or [])]}
    if schema is not None and model not in _NO_STRUCTURED:
        body["format"] = schema
    try:
        resp = httpx.post(OLLAMA_URL, json=body, timeout=timeout)
        if resp.status_code == 501 and "format" in body:
            _NO_STRUCTURED.add(model)
            body.pop("format")
            resp = httpx.post(OLLAMA_URL, json=body, timeout=timeout)
    except httpx.HTTPError as e:  # not running, refused, timed out
        raise OllamaUnavailable(f"Ollama not reachable at {OLLAMA_URL}: {e}") from e
    if resp.status_code == 404:
        raise OllamaUnavailable(f"model {model!r} not installed (ollama pull {model})")
    resp.raise_for_status()
    return resp.json()["message"]["content"].strip()
