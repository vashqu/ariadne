"""TREC Clinical Trials 2021 + 2022: topics, expert judgments and the judged trials.

  uv run python -m evals.trec           # download topics/qrels, fetch judged trials, build data/evals/index/

The judgments were made against an April 2021 ClinicalTrials.gov snapshot. We re-fetch the judged trials from the
current API instead of downloading the 1.8 GB snapshot, so our existing normalizer is reused. A few trials changed
since 2021; this affects every run equally, so comparisons between runs stay fair (absolute scores are not directly
comparable with published TREC results).

Corpus = every judged trial of both years (~48.7k, ~8x our real Greek corpus). Judged trials were pooled from
participants' top results, so they are hard distractors for each other.
"""

from __future__ import annotations

import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import httpx

from ingest.common import DATA_DIR, PoliteClient, compress, connect, decompress, now_iso

EVAL_DIR = DATA_DIR / "evals"
TREC_DIR = EVAL_DIR / "trec"
DB_PATH = EVAL_DIR / "trec.db"
INDEX_DIR = EVAL_DIR / "index"
CACHE_PATH = EVAL_DIR / "embed_cache.sqlite"
ALL_STATUSES = ("recruiting", "not_yet_recruiting", "closed")

SOURCES = {
    "topics2021.xml": "https://www.trec-cds.org/topics2021.xml",
    "topics2022.xml": "https://www.trec-cds.org/topics2022.xml",
    "qrels2021.txt": "https://trec.nist.gov/data/trials/qrels2021.txt",
    "qrels2022.txt": "https://trec.nist.gov/data/trials/qrels2022.txt",
}
API = "https://clinicaltrials.gov/api/v2/studies"
ID_BATCH = 400


@dataclass
class Topic:
    id: str  # "2021-1", "2022-50"
    text: str


def download(log=print) -> None:
    TREC_DIR.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        path = TREC_DIR / name
        if not path.exists():
            log(f"[trec] downloading {url}")
            path.write_bytes(httpx.get(url, follow_redirects=True, timeout=60).raise_for_status().content)


def load_topics() -> list[Topic]:
    out = []
    for year in ("2021", "2022"):
        root = ET.parse(TREC_DIR / f"topics{year}.xml").getroot()
        for t in root.iter("topic"):
            out.append(Topic(f"{year}-{t.get('number')}", re.sub(r"\s+", " ", t.text or "").strip()))
    return out


def load_qrels() -> dict[str, dict[str, int]]:
    """{topic_id: {nct_id: grade}}. Grades: 2 eligible, 1 excluded, 0 not relevant."""
    out: dict[str, dict[str, int]] = {}
    for year in ("2021", "2022"):
        for line in (TREC_DIR / f"qrels{year}.txt").read_text().splitlines():
            if line.strip():
                topic, _, nct, grade = line.split()
                out.setdefault(f"{year}-{topic}", {})[nct] = int(grade)
    return out


def fetch_trials(conn: sqlite3.Connection, nct_ids: list[str], log=print) -> None:
    have = {r for (r,) in conn.execute("SELECT nct_id FROM raw_ctgov")}
    todo = sorted(set(nct_ids) - have)
    log(f"[trec] {len(have)} trials already downloaded, {len(todo)} to fetch")
    client = PoliteClient(min_interval=1.5)
    try:
        for i in range(0, len(todo), ID_BATCH):
            batch = todo[i:i + ID_BATCH]
            params = {"filter.ids": ",".join(batch), "fields": "protocolSection", "pageSize": 1000, "format": "json"}
            studies = client.get(API, params=params).json().get("studies", [])
            rows = []
            for s in studies:
                ps = s["protocolSection"]
                updated = ps.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date")
                rows.append((ps["identificationModule"]["nctId"], updated, compress(json.dumps(s)), now_iso()))
            conn.executemany("INSERT OR REPLACE INTO raw_ctgov(nct_id,last_updated,json_z,fetched_at) VALUES (?,?,?,?)",
                             rows)
            conn.commit()
            log(f"[trec] fetched {min(i + ID_BATCH, len(todo))}/{len(todo)}")
    finally:
        client.close()
    missing = set(nct_ids) - {r for (r,) in conn.execute("SELECT nct_id FROM raw_ctgov")}
    log(f"[trec] {len(missing)} judged trials no longer available from the API")


def build_trials(conn: sqlite3.Connection, log=print) -> None:
    from ingest import normalize_ctgov
    from ingest.merge import merge_pair

    conn.execute("DELETE FROM trials")
    rows = []
    for (z,) in conn.execute("SELECT json_z FROM raw_ctgov"):
        m = merge_pair(normalize_ctgov.normalize(json.loads(decompress(z))), None)
        rows.append((m.trial_id, m.nct_id, m.euct_id, json.dumps(m.sources), m.status_tag, m.model_dump_json()))
    conn.executemany("INSERT INTO trials(trial_id,nct_id,euct_id,sources,status_tag,record_json) VALUES (?,?,?,?,?,?)",
                     rows)
    conn.commit()
    log(f"[trec] {len(rows)} trials normalized")


def main() -> None:
    from index.build import build

    download()
    qrels = load_qrels()
    conn = connect(DB_PATH)
    fetch_trials(conn, sorted({n for judged in qrels.values() for n in judged}))
    build_trials(conn)
    conn.close()
    build(db_path=DB_PATH, out_dir=INDEX_DIR, shards={"all": ALL_STATUSES}, cache_path=CACHE_PATH, keep_float=True)


if __name__ == "__main__":
    main()
