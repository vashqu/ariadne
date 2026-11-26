"""Download and merge trials:  uv run python -m ingest [--skip-fetch] [--only ctgov|ctis]"""

from __future__ import annotations

import argparse

from . import fetch_ctgov, fetch_ctis, merge
from .common import DB_PATH, connect


def main() -> None:
    ap = argparse.ArgumentParser(description="Download Greek clinical trials and build data/trials.db")
    ap.add_argument("--skip-fetch", action="store_true", help="only re-normalize and merge stored raw data")
    ap.add_argument("--only", choices=["ctgov", "ctis"], help="fetch only one source")
    args = ap.parse_args()

    conn = connect()
    if not args.skip_fetch:
        if args.only in (None, "ctgov"):
            fetch_ctgov.fetch(conn)
        if args.only in (None, "ctis"):
            fetch_ctis.fetch(conn)
    merge.build(conn)
    print(f"done → {DB_PATH}")


if __name__ == "__main__":
    main()
