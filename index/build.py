"""Build the portable search index from data/trials.db.

  uv run python -m index [--keep-float]

Output (DESIGN §9), one folder per status shard:
  data/index/manifest.json
  data/index/{open,closed}/ trials.json chunks.json bm25.json vectors.i8 scales.f32 [vectors.f32]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
from pathlib import Path

import numpy as np

from core import bm25, embed, text
from ingest.common import DATA_DIR, DB_PATH

INDEX_DIR = DATA_DIR / "index"
CACHE_PATH = DATA_DIR / "embed_cache.sqlite"
SHARDS = {"open": ("recruiting", "not_yet_recruiting"), "closed": ("closed",)}
CHUNK_TOKENS = 400  # inclusion text per chunk; the title is added as the first sentence of the pair


# --- trial text ---------------------------------------------------------------------------------

def display_title(t: dict) -> str:
    return t.get("brief_title_en") or t.get("title_en") or ""


def overview_text(t: dict) -> str:
    parts = []
    if t.get("conditions_en"):
        parts.append("Conditions: " + "; ".join(t["conditions_en"]) + ".")
    if t.get("keywords"):
        parts.append("Keywords: " + "; ".join(t["keywords"]) + ".")
    if t.get("title_en") and t["title_en"] != display_title(t):
        parts.append(t["title_en"])
    if t.get("summary_en"):
        parts.append(t["summary_en"])
    return " ".join(parts)


def inclusion_items(t: dict) -> list[str]:
    # Exclusion criteria are never embedded or indexed (DESIGN §3.3), nor is unsplit eligibility text.
    return t.get("inclusion_en", []) if t.get("eligibility_split_ok", True) else []


def bm25_tokens(t: dict) -> list[str]:
    title_and_conditions = " ".join([display_title(t), t.get("title_el") or "",
                                     " ".join(t.get("conditions_en", [])), " ".join(t.get("conditions_el", []))])
    rest = " ".join([
        t.get("title_en") or "", " ".join(t.get("keywords", [])), t.get("summary_en") or "",
        t.get("summary_el") or "", " ".join(inclusion_items(t)),
        " ".join(t.get("inclusion_el", []) if t.get("eligibility_split_ok", True) else []),
    ])
    tc = text.tokenize(title_and_conditions)
    return tc + tc + text.tokenize(rest)  # title + conditions count double


def make_chunks(t: dict, count_tokens) -> list[tuple[str, str, str]]:
    """[(label, title, text)]: one overview chunk, then inclusion criteria packed into ≤CHUNK_TOKENS chunks."""
    title = display_title(t)
    chunks = [("overview", title, overview_text(t))]
    current, size, n = [], 0, 0
    for item in inclusion_items(t):
        k = count_tokens(item)
        if current and size + k > CHUNK_TOKENS:
            n += 1
            chunks.append((f"inclusion#{n}", title, "Inclusion criteria: " + " ".join(current)))
            current, size = [], 0
        current.append(item)
        size += k
    if current:
        n += 1
        chunks.append((f"inclusion#{n}", title, "Inclusion criteria: " + " ".join(current)))
    return chunks


def compact(t: dict) -> dict:
    """Trial record for trials.json: drop empty fields to keep the file small."""
    return {k: v for k, v in t.items() if v not in (None, [], {}, "")}


# --- embedding cache ----------------------------------------------------------------------------

class EmbedCache:
    def __init__(self, path: Path, model_key: str):
        self.conn = sqlite3.connect(path)
        self.conn.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, vec BLOB NOT NULL)")
        self.model_key = model_key

    def key(self, title: str, body: str) -> str:
        return hashlib.sha1(f"{self.model_key}\x00{title}\x00{body}".encode()).hexdigest()

    def get_many(self, keys: list[str]) -> dict[str, np.ndarray]:
        out = {}
        for i in range(0, len(keys), 500):
            batch = keys[i:i + 500]
            q = f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(batch))})"
            out.update({k: np.frombuffer(v, dtype=np.float32) for k, v in self.conn.execute(q, batch)})
        return out

    def put_many(self, items: list[tuple[str, np.ndarray]]) -> None:
        self.conn.executemany("INSERT OR REPLACE INTO emb VALUES (?,?)",
                              [(k, v.astype(np.float32).tobytes()) for k, v in items])
        self.conn.commit()


def embed_chunks(chunks: list[tuple[str, str]], encoder: embed.ArticleEncoder, cache: EmbedCache, log) -> np.ndarray:
    keys = [cache.key(t, b) for t, b in chunks]
    found = cache.get_many(keys)
    todo = [i for i, k in enumerate(keys) if k not in found]
    log(f"[index]   {len(chunks) - len(todo)} chunks cached, {len(todo)} to embed")
    step = 256
    for s in range(0, len(todo), step):
        idx = todo[s:s + step]
        vecs = encoder.encode([chunks[i] for i in idx])
        cache.put_many([(keys[i], v) for i, v in zip(idx, vecs)])
        found.update({keys[i]: v for i, v in zip(idx, vecs)})
        log(f"[index]   embedded {min(s + step, len(todo))}/{len(todo)}")
    return np.stack([found[k] for k in keys]) if keys else np.zeros((0, embed.DIM), np.float32)


# --- build --------------------------------------------------------------------------------------

def data_fetched_at(conn: sqlite3.Connection) -> dict[str, str | None]:
    """Each source's last complete download (ingest.common.record_success); databases from before that table
    existed fall back to the newest stored record."""
    log = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'fetch_log'").fetchone():
        log = dict(conn.execute("SELECT source, last_success FROM fetch_log").fetchall())
    return {
        "ctgov": log.get("ctgov") or conn.execute("SELECT max(fetched_at) FROM raw_ctgov").fetchone()[0],
        "ctis": log.get("ctis") or conn.execute("SELECT max(fetched_at) FROM raw_ctis").fetchone()[0],
    }


def build(keep_float: bool = False, log=print, db_path: Path = DB_PATH, out_dir: Path = INDEX_DIR,
          shards: dict[str, tuple[str, ...]] = SHARDS, cache_path: Path = CACHE_PATH) -> dict:
    """Defaults build the real index; the eval harness passes its own database, folder and shards."""
    conn = sqlite3.connect(db_path)
    trials = [json.loads(r) for (r,) in conn.execute("SELECT record_json FROM trials ORDER BY trial_id")]
    encoder = embed.ArticleEncoder()
    cache = EmbedCache(cache_path, f"{embed.ARTICLE_MODEL}@{embed.ARTICLE_REVISION}")
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "version": 1,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "data_fetched_at": data_fetched_at(conn),
        "embedding": {
            "query_model": embed.QUERY_MODEL, "query_revision": embed.QUERY_REVISION,
            "article_model": embed.ARTICLE_MODEL, "article_revision": embed.ARTICLE_REVISION,
            "dim": embed.DIM, "quantization": "int8-per-vector", "similarity": "dot",
        },
        "tokenizer_version": text.TOKENIZER_VERSION,
        "shards": {},
    }

    for shard, statuses in shards.items():
        rows = [t for t in trials if t["status_tag"] in statuses]
        log(f"[index] shard '{shard}': {len(rows)} trials")
        out = out_dir / shard
        out.mkdir(exist_ok=True)

        chunk_map, chunk_inputs = [], []
        for i, t in enumerate(rows):
            for label, title, body in make_chunks(t, encoder.count_tokens):
                chunk_map.append([i, label])
                chunk_inputs.append((title, body))
        vecs = embed_chunks(chunk_inputs, encoder, cache, log)
        q, scales = embed.quantize(vecs)
        q.tofile(out / "vectors.i8")
        scales.tofile(out / "scales.f32")
        if keep_float:
            vecs.astype(np.float32).tofile(out / "vectors.f32")

        index = bm25.build([bm25_tokens(t) for t in rows])
        (out / "bm25.json").write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False))
        (out / "chunks.json").write_text(json.dumps(chunk_map, separators=(",", ":")))
        (out / "trials.json").write_text(json.dumps([compact(t) for t in rows], separators=(",", ":"), ensure_ascii=False))

        files = {p.name: p.stat().st_size for p in sorted(out.iterdir())}
        manifest["shards"][shard] = {"statuses": list(statuses), "trials": len(rows), "chunks": len(chunk_map),
                                     "files": files}
        log(f"[index]   {len(chunk_map)} chunks; sizes: " + ", ".join(f"{k} {v / 1e6:.1f} MB" for k, v in files.items()))

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    log(f"[index] done → {out_dir}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Build data/index/ from data/trials.db")
    ap.add_argument("--keep-float", action="store_true", help="also write float32 vectors (for the int8 eval)")
    build(keep_float=ap.parse_args().keep_float)


if __name__ == "__main__":
    main()
