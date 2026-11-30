"""Download and merge trials:  uv run python -m ingest [--skip-fetch] [--only ctgov|ctis] [--keep-going] [--min-ratio R]

The weekly GitHub Action (.github/workflows/site.yml) runs it with --no-personal-data (ingest/privacy.py: its database
is published as a release asset) --keep-going --min-ratio 0.8: if one registry
can't be reached (CTIS has refused requests before), its last good data is kept and the other is still refreshed;
if the merged table shrinks by more than 20%, something went wrong and the site isn't updated.
"""

from __future__ import annotations

import argparse
import sys
import traceback

from . import fetch_ctgov, fetch_ctis, merge, privacy
from .common import DB_PATH, connect

OPEN = ("recruiting", "not_yet_recruiting")


def counts(conn) -> dict[str, int]:
    rows = dict(conn.execute("SELECT status_tag, count(*) FROM trials GROUP BY status_tag").fetchall())
    return {"all": sum(rows.values()), "open": sum(rows.get(s, 0) for s in OPEN)}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Download Greek clinical trials and build data/trials.db")
    ap.add_argument("--skip-fetch", action="store_true", help="only re-normalize and merge stored raw data")
    ap.add_argument("--only", choices=["ctgov", "ctis"], help="fetch only one source")
    ap.add_argument("--keep-going", action="store_true",
                    help="if a source fails, keep its stored data and continue (fails only if every source fails)")
    ap.add_argument("--min-ratio", type=float, default=0.0,
                    help="fail if the merged trials (all, or open) drop below this share of the previous build")
    ap.add_argument("--no-personal-data", action="store_true",
                    help="don't keep named people (investigators, contacts) from the records; also removes them from "
                         "what is already stored (ingest/privacy.py)")
    args = ap.parse_args(argv)

    conn = connect(DB_PATH)
    before = counts(conn)
    failed, tried = [], []
    if not args.skip_fetch:
        for name, mod in (("ctgov", fetch_ctgov), ("ctis", fetch_ctis)):
            if args.only not in (None, name):
                continue
            tried.append(name)
            try:
                mod.fetch(conn, personal_data=not args.no_personal_data)
            except Exception:
                if not args.keep_going:
                    raise
                conn.rollback()
                failed.append(name)
                print(f"::warning::[{name}] download failed, its last good data is kept", flush=True)
                traceback.print_exc()
        if tried and failed == tried:
            sys.exit(f"every download failed ({', '.join(failed)})")
    if args.no_personal_data:
        print(f"personal data removed from {privacy.scrub_stored(conn)} stored records")
    merge.build(conn)
    if args.no_personal_data:
        conn.execute("VACUUM")  # the merged table was rewritten: no old rows left in free pages
        if left := privacy.personal_data_left(conn):
            sys.exit(f"personal data still stored: {left[:5]}")
    after = counts(conn)
    print(f"trials: {before['all']} → {after['all']}, open: {before['open']} → {after['open']}")
    for k in ("all", "open"):
        if before[k] and after[k] < args.min_ratio * before[k]:
            sys.exit(f"{k} trials dropped from {before[k]} to {after[k]} (below {args.min_ratio:.0%}): not updating")
    print(f"done → {DB_PATH}")


if __name__ == "__main__":
    main()
