"""Personal data in the registry records (DESIGN §8).

Both registries publish named people on purpose: CTIS shows each site's principal investigator (name, professional
phone and email, Regulation (EU) 536/2014 Art. 81 transparency), ClinicalTrials.gov shows central and site contacts,
officials and the responsible investigator. That publication rests on the registries' own legal basis. Whoever
republishes it becomes a controller of it, and ARIADNE doesn't need it: the public copies (the static site and the
`data` release of the weekly Action) carry no contact details at all, and the site points to the official registry.

  uv run python -m ingest --no-personal-data   # remove them while downloading, and from what is stored (the Action)
  uv run python -m ingest.privacy [DB]         # check a database: lists anything left, exit 1 if any

The local app keeps the full records by default, as downloaded, on the user's machine only.

Why no contact details at all rather than "only organisations' ones" (measured 2026-11-30): a CTIS site's
"organisation" email is the investigator's own at 67,570 of 68,584 sites (98.5%), and sponsors' "functional" public
and scientific contact points are often a named doctor with a personal address (academic sponsors), as are some
contractors' addresses. Nothing in the data tells the two apart, so the public copies keep no contact points, emails
or phone numbers; an address inside free text becomes "[email removed]". Kept: organisation names, sites' names and
addresses, everything about the trial itself.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

from .common import DB_PATH, compress, decompress

# Whole objects that describe people or contact points
CTIS_DROP = {"personInfo", "publicContacts", "scientificContacts"}
CTGOV_DROP = {"centralContacts", "overallOfficials", "contacts", "investigatorFullName", "investigatorTitle",
              "oldNameTitle"}
# Any field holding an email address or a phone number, wherever it is
CONTACT_FIELD = re.compile(r"(?i)e-?mail|phone|telephone|fax")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
EMAIL_REMOVED = "[email removed]"


def _drop(obj, keys: set[str]):
    if isinstance(obj, dict):
        return {k: _drop(v, keys) for k, v in obj.items() if k not in keys and not CONTACT_FIELD.search(k)}
    if isinstance(obj, list):
        return [_drop(x, keys) for x in obj]
    if isinstance(obj, str):  # addresses inside free text (data-sharing statements, a few descriptions and criteria)
        return EMAIL.sub(EMAIL_REMOVED, obj)
    return obj


def scrub_ctis(full: dict) -> dict:
    return _drop(full, CTIS_DROP)


def scrub_ctgov(study: dict) -> dict:
    return _drop(study, CTGOV_DROP)


SCRUB = {"raw_ctgov": ("nct_id", scrub_ctgov), "raw_ctis": ("ct_number", scrub_ctis)}


def scrub_stored(conn: sqlite3.Connection) -> int:
    """Removes contact details from every stored record, then rewrites the file so no deleted bytes remain."""
    changed = 0
    for table, (key, scrub) in SCRUB.items():
        updates = []
        for k, z in conn.execute(f"SELECT {key}, json_z FROM {table}"):
            raw = json.loads(decompress(z))
            clean = scrub(raw)
            if clean != raw:
                updates.append((compress(json.dumps(clean)), k))
        conn.executemany(f"UPDATE {table} SET json_z = ? WHERE {key} = ?", updates)
        changed += len(updates)
    conn.commit()
    conn.execute("VACUUM")
    return changed


def _left(obj, path: str, drop: set[str], out: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}"
            if (k in drop or CONTACT_FIELD.search(k)) and v not in (None, "", [], {}):
                out.append(p)
            _left(v, p, drop, out)
    elif isinstance(obj, list):
        for x in obj:
            _left(x, path, drop, out)
    elif isinstance(obj, str) and EMAIL.search(obj):
        out.append(f"{path} (an email address in the text)")


def personal_data_left(conn: sqlite3.Connection) -> list[str]:
    """Where contact details remain (empty: none): raw records, merged trials and the file's free pages."""
    found = []
    for table, drop in (("raw_ctgov", CTGOV_DROP), ("raw_ctis", CTIS_DROP)):
        key = SCRUB[table][0]
        for k, z in conn.execute(f"SELECT {key}, json_z FROM {table}"):
            hits: list[str] = []
            _left(json.loads(decompress(z)), "", drop, hits)
            found += [f"{table} {k}: {h}" for h in hits[:3]]
    for tid, rec in conn.execute("SELECT trial_id, record_json FROM trials"):
        hits = []
        _left(json.loads(rec), "", set(), hits)
        found += [f"trials {tid}: {h}" for h in hits[:3]]
    if conn.execute("PRAGMA freelist_count").fetchone()[0]:
        found.append("free pages (deleted data still in the file): VACUUM")
    return found


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DB_PATH
    found = personal_data_left(sqlite3.connect(path))
    for f in found[:20]:
        print(f"::error::{f}")
    if found:
        sys.exit(f"{path}: contact details in {len(found)} places")
    print(f"{path}: no contact details")


if __name__ == "__main__":
    main()
