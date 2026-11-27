"""Greek → English translation backends for runs B (Qwen via Ollama) and C (Opus-MT). Results are cached.

All translation runs locally: Ollama on localhost, Opus-MT through transformers.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import cached_property
from pathlib import Path

import httpx

from .trec import EVAL_DIR

CACHE_DIR = EVAL_DIR / "translations"
OPUS_MT = "Helsinki-NLP/opus-mt-tc-big-el-en"  # CC-BY-4.0
OPUS_MT_REVISION = "a69108562775c6727edf3540346f9d8900b73634"
OLLAMA_URL = "http://localhost:11434/api/chat"
PROMPT = (
    "Translate this Greek patient description into English. Keep every medical term, drug name, number, unit and "
    "abbreviation. Expand Greek medical abbreviations into the English term. Output only the translation."
)


_MAX_WORDS = 40  # Marian drops the tail of long inputs (seen on long medical-history lists)


def _split_sentences(text: str) -> list[str]:
    out = []
    for s in re.split(r"(?<=[.;!?··])\s+", text.strip()):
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

        tok = MarianTokenizer.from_pretrained(OPUS_MT, revision=OPUS_MT_REVISION)
        model = MarianMTModel.from_pretrained(OPUS_MT, revision=OPUS_MT_REVISION)
        # transformers 5 loads this checkpoint's stale lm_head instead of tying it to the embeddings, which
        # produces gibberish. Re-tie it explicitly (verified: correct translations afterwards).
        model.lm_head.weight = model.model.decoder.embed_tokens.weight
        from core.embed import _device

        return tok, model.to(_device()).eval()

    def translate(self, text: str) -> str:
        import torch

        tok, model = self._model
        sentences = _split_sentences(text)  # Marian models are trained on sentences, not paragraphs
        out = []
        for i in range(0, len(sentences), 16):
            enc = tok(sentences[i:i + 16], return_tensors="pt", padding=True, truncation=True,
                      max_length=512).to(model.device)
            with torch.inference_mode():
                gen = model.generate(**enc, num_beams=4, max_new_tokens=512)
            out += tok.batch_decode(gen, skip_special_tokens=True)
        return " ".join(out)


class Ollama:
    def __init__(self, model: str):
        self.model = model
        self.name = f"ollama-{model.replace(':', '_').replace('/', '_')}"

    def translate(self, text: str) -> str:
        body = {"model": self.model, "stream": False, "think": False, "options": {"temperature": 0, "seed": 0},
                "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]}
        resp = httpx.post(OLLAMA_URL, json=body, timeout=600).raise_for_status().json()
        return resp["message"]["content"].strip()


def backend(spec: str):
    if spec == "opus-mt":
        return OpusMT()
    if spec.startswith("ollama:"):
        return Ollama(spec.split(":", 1)[1])
    raise ValueError(f"unknown translator {spec!r} (use opus-mt or ollama:<model>)")


def translate_all(spec: str, texts: list[str], log=print) -> list[str]:
    tr = backend(spec)
    path: Path = CACHE_DIR / f"{tr.name}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    out = []
    for i, t in enumerate(texts, 1):
        key = hashlib.sha1(t.encode()).hexdigest()
        if key not in cache:
            cache[key] = tr.translate(t)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
            log(f"[translate] {tr.name}: {i}/{len(texts)}")
        out.append(cache[key])
    return out
