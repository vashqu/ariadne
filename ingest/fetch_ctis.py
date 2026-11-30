"""Download EU CTIS trials with Greece as a member state concerned.

The CTIS public API (euclinicaltrials.eu/ctis-public-api) is public but undocumented, so it may change.
Greece is selected with `msc=[300]` (ISO 3166 numeric code).
"""

from __future__ import annotations

import json
import sqlite3

from .common import PoliteClient, compress, now_iso, record_success
from .privacy import scrub_ctis

BASE = "https://euclinicaltrials.eu/ctis-public-api"
GREECE_MSC = 300
PAGE_SIZE = 200


def list_trials(client: PoliteClient, log=print) -> list[dict]:
    page, out = 1, []
    while True:
        body = {
            "pagination": {"page": page, "size": PAGE_SIZE},
            "sort": {"property": "decisionDate", "direction": "DESC"},
            "searchCriteria": {"msc": [GREECE_MSC]},
        }
        data = client.post(f"{BASE}/search", json=body).json()
        out.extend(data.get("data", []))
        pg = data["pagination"]
        if page == 1:
            log(f"[ctis] {pg['totalRecords']} trials list Greece")
        if not pg.get("nextPage"):
            return out
        page += 1


def fetch(conn: sqlite3.Connection, log=print, personal_data: bool = True) -> int:
    client = PoliteClient(min_interval=0.3)
    try:
        listing = list_trials(client, log)
        stored = dict(conn.execute("SELECT ct_number, last_updated FROM raw_ctis").fetchall())
        todo = [t for t in listing if stored.get(t["ctNumber"]) != (t.get("lastUpdated") or "")
                or t["ctNumber"] not in stored]
        log(f"[ctis] {len(todo)} new or updated, {len(listing) - len(todo)} unchanged")
        for i, t in enumerate(todo, 1):
            ct = t["ctNumber"]
            full = client.get(f"{BASE}/retrieve/{ct}").json()
            conn.execute(
                "INSERT OR REPLACE INTO raw_ctis(ct_number,last_updated,json_z,fetched_at) VALUES (?,?,?,?)",
                (ct, t.get("lastUpdated") or "", compress(json.dumps(full if personal_data else scrub_ctis(full))), now_iso()),
            )
            if i % 50 == 0 or i == len(todo):
                conn.commit()
                log(f"[ctis] retrieved {i}/{len(todo)}")
        conn.commit()
        record_success(conn, "ctis")
    finally:
        client.close()
    return len(listing)
