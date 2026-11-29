"""Model status and management for the LLM toggle (DESIGN §5): Ollama's Qwen model and the Opus-MT cache.

Only the model name is ever sent to Ollama here, never patient text. Downloads come from Ollama's registry
(Qwen) or Hugging Face at a pinned revision (Opus-MT, on first use of the no-LLM mode).
"""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from core.translate import DEFAULT_LLM, OLLAMA_URL, OPUS_MT, OPUS_MT_REVISION

OLLAMA = OLLAMA_URL.rsplit("/api/", 1)[0]
MODEL = DEFAULT_LLM
DOWNLOAD_GB = 4.0  # measured (DESIGN §5)
OPUS_MT_GB = 0.6


def opus_mt_cached() -> bool:
    try:
        from huggingface_hub import snapshot_download

        snapshot_download(OPUS_MT, revision=OPUS_MT_REVISION, local_files_only=True)
        return True
    except Exception:  # not downloaded yet (or no cache): it downloads on first no-LLM parse
        return False


def status(model: str = MODEL) -> dict:
    out = {"model": model, "download_gb": DOWNLOAD_GB, "opus_mt_gb": OPUS_MT_GB, "running": False,
           "installed": False}
    try:
        resp = httpx.get(f"{OLLAMA}/api/tags", timeout=2)
        resp.raise_for_status()
    except httpx.HTTPError:
        return out
    names = {n for m in resp.json().get("models", []) for n in (m.get("name"), m.get("model")) if n}
    out.update(running=True, installed=model in names or f"{model}:latest" in names)
    return out


def pull(model: str = MODEL) -> Iterator[dict]:
    """Ollama's download progress events ({status, total, completed}); ends with {"status": "success"}
    or an {"error": ...} event."""
    try:
        with httpx.stream("POST", f"{OLLAMA}/api/pull", json={"model": model, "stream": True}, timeout=None) as r:
            if r.status_code != 200:
                yield {"error": f"Ollama answered {r.status_code}"}
                return
            for line in r.iter_lines():
                if line.strip():
                    yield json.loads(line)
    except httpx.HTTPError as e:
        yield {"error": f"Ollama not reachable: {type(e).__name__}"}


def delete(model: str = MODEL) -> bool:
    try:
        resp = httpx.request("DELETE", f"{OLLAMA}/api/delete", json={"model": model}, timeout=30)
    except httpx.HTTPError:
        return False
    return resp.status_code == 200
