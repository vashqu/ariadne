"""Paths, database setup and a polite HTTP client."""

from __future__ import annotations

import sqlite3
import time
import zlib
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "trials.db"

# Generic client name: no personal details are sent to the registries.
USER_AGENT = "ariadne/0.1 (open-source research tool)"
RETRYABLE = {429, 500, 502, 503, 504}

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_ctgov (
    nct_id       TEXT PRIMARY KEY,
    last_updated TEXT,
    json_z       BLOB NOT NULL,   -- zlib-compressed study JSON
    fetched_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_ctis (
    ct_number    TEXT PRIMARY KEY,
    last_updated TEXT,            -- from the search listing; used to skip unchanged records
    json_z       BLOB NOT NULL,   -- zlib-compressed full trial JSON
    fetched_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trials (
    trial_id     TEXT PRIMARY KEY,  -- NCT id when known, else EU CT number
    nct_id       TEXT,
    euct_id      TEXT,
    sources      TEXT NOT NULL,     -- JSON list, e.g. ["ctgov","ctis"]
    status_tag   TEXT NOT NULL,
    record_json  TEXT NOT NULL      -- merged record (JSON)
);
CREATE INDEX IF NOT EXISTS idx_trials_status ON trials(status_tag);
CREATE TABLE IF NOT EXISTS fetch_log (
    source       TEXT PRIMARY KEY,  -- 'ctgov' | 'ctis'
    last_success TEXT NOT NULL      -- end of the last complete download (shown in the footer)
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def record_success(conn: sqlite3.Connection, source: str) -> None:
    """A complete download of `source`: its date in the footer moves even when no trial changed."""
    conn.execute("INSERT OR REPLACE INTO fetch_log(source, last_success) VALUES (?, ?)", (source, now_iso()))
    conn.commit()


def compress(text: str) -> bytes:
    return zlib.compress(text.encode("utf-8"), level=6)


def decompress(blob: bytes) -> str:
    return zlib.decompress(blob).decode("utf-8")


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())


class PoliteClient:
    """httpx client with a minimum delay between requests and retries with backoff."""

    def __init__(self, min_interval: float = 0.5, retries: int = 4, timeout: float = 60.0):
        self._client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=timeout)
        self._min_interval = min_interval
        self._retries = retries
        self._last = 0.0

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        for attempt in range(self._retries + 1):
            wait = self._min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                resp = self._client.request(method, url, **kwargs)
            except httpx.TransportError:
                if attempt == self._retries:
                    raise
                time.sleep(2**attempt * 2)
                continue
            if resp.status_code in RETRYABLE and attempt < self._retries:
                time.sleep(2**attempt * 2)
                continue
            resp.raise_for_status()  # non-retryable errors (e.g. 404) fail immediately
            return resp
        raise AssertionError("unreachable")

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def close(self) -> None:
        self._client.close()
