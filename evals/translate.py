"""Cached Greek → English translation for runs B (Qwen via Ollama) and C (Opus-MT). Backends live in core.translate.

Run B uses a plain translation prompt (step 3). The step-4 parser (core.parse) translates and extracts fields in
one JSON call instead; evals/run_parse.py measures that.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from core.translate import OpusMT, ollama_chat

from .trec import EVAL_DIR

CACHE_DIR = EVAL_DIR / "translations"
PROMPT = (
    "Translate this Greek patient description into English. Keep every medical term, drug name, number, unit and "
    "abbreviation. Expand Greek medical abbreviations into the English term. Output only the translation."
)


class Ollama:
    def __init__(self, model: str):
        self.model = model
        self.name = f"ollama-{model.replace(':', '_').replace('/', '_')}"

    def translate(self, text: str) -> str:
        return ollama_chat(self.model, PROMPT, text, timeout=600)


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
