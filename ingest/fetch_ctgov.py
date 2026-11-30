"""Download ClinicalTrials.gov studies with at least one site in Greece (API v2)."""

from __future__ import annotations

import json
import sqlite3

from .common import PoliteClient, compress, now_iso, record_success
from .privacy import scrub_ctgov

API = "https://clinicaltrials.gov/api/v2/studies"
# protocolSection holds everything we need; resultsSection is large and not needed.
FIELDS = "protocolSection"


def has_greek_site(study: dict) -> bool:
    """`query.locn=Greece` also matches places like Greece, New York, so we check site countries."""
    locs = study.get("protocolSection", {}).get("contactsLocationsModule", {}).get("locations", [])
    return any((loc.get("country") or "").strip().lower() == "greece" for loc in locs)


def fetch(conn: sqlite3.Connection, log=print, personal_data: bool = True) -> int:
    client = PoliteClient(min_interval=1.5)  # API allows ~50 requests/min
    params = {"query.locn": "Greece", "fields": FIELDS, "pageSize": 1000, "countTotal": "true", "format": "json"}
    total_seen = kept = 0
    page_token = None
    try:
        while True:
            if page_token:
                params["pageToken"] = page_token
            data = client.get(API, params=params).json()
            if total_seen == 0:
                log(f"[ctgov] {data.get('totalCount')} studies match 'Greece' in location")
            rows = []
            for study in data.get("studies", []):
                total_seen += 1
                if not has_greek_site(study):
                    continue
                ps = study["protocolSection"]
                nct = ps["identificationModule"]["nctId"]
                updated = ps.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date")
                rows.append((nct, updated, compress(json.dumps(study if personal_data else scrub_ctgov(study))), now_iso()))
            conn.executemany(
                "INSERT OR REPLACE INTO raw_ctgov(nct_id,last_updated,json_z,fetched_at) VALUES (?,?,?,?)", rows
            )
            conn.commit()
            kept += len(rows)
            log(f"[ctgov] fetched {total_seen}, kept {kept} with a Greek site")
            page_token = data.get("nextPageToken")
            if not page_token:
                break
        record_success(conn, "ctgov")
    finally:
        client.close()
    return kept
