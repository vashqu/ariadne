"""Check that the hosted search pack serves exactly the files in pages/search_pack.json (DESIGN §10 step 6d).

  python -m pages.hosted              # quick: sizes and SHA-256 from Hugging Face's headers (large files), small files hashed
  python -m pages.hosted --full       # download every file (414 MB) and hash it

The browser checks every file again after download; this catches a broken or moved repository before a deploy.
Standard library only, so it runs in the app's environment and in the pack's (pages/publish_pack.py).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent / "search_pack.json"
USER_AGENT = "ariadne/0.1 (open-source research tool)"  # generic: no personal details
SMALL = 4_000_000  # files up to this size are downloaded and hashed even in the quick check


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _open(url: str, method: str = "GET", follow: bool = True):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(*([] if follow else [_NoRedirect()]))
    try:
        return opener.open(req, timeout=60)
    except urllib.error.HTTPError as e:
        if not follow and 300 <= e.code < 400:
            return e  # the headers of the redirect (Hugging Face puts size and SHA-256 there)
        raise


def _download_sha256(url: str) -> tuple[int, str]:
    h, n = hashlib.sha256(), 0
    with _open(url) as r:
        while chunk := r.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
    return n, h.hexdigest()


def check(manifest: dict, base_url: str | None = None, full: bool = False, log=print) -> list[str]:
    """Problems found (empty: the hosted files are the manifest's)."""
    base = base_url or manifest.get("hosted", {}).get("base_url")
    if not base:
        return ["search_pack.json has no hosted base_url (run pages/publish_pack.py)"]
    problems = []
    for f in manifest["files"]:
        url = base + f["path"]
        try:
            if full or f["bytes"] <= SMALL:
                size, digest = _download_sha256(url)
            else:
                r = _open(url, "HEAD", follow=False)
                size = int(r.headers.get("X-Linked-Size") or r.headers.get("Content-Length") or -1)
                digest = (r.headers.get("X-Linked-Etag") or "").strip('"')
                if len(digest) != 64:  # not a large-file pointer: download it
                    size, digest = _download_sha256(url)
        except (urllib.error.URLError, OSError) as e:
            problems.append(f"{f['path']}: {e}")
            continue
        if (size, digest) != (f["bytes"], f["sha256"]):
            problems.append(f"{f['path']}: {size} bytes, sha256 {digest[:12]}…; expected {f['bytes']}, {f['sha256'][:12]}…")
        else:
            log(f"  ok  {f['path']}")
    return problems


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--base-url", help="check this folder URL instead of the manifest's hosted one")
    ap.add_argument("--full", action="store_true", help="download and hash every file")
    a = ap.parse_args()
    problems = check(json.loads(a.manifest.read_text()), a.base_url, a.full)
    for p in problems:
        print(f"::error::{p}", file=sys.stderr)
    if problems:
        sys.exit(f"the hosted search pack differs from {a.manifest.name}")
    print("hosted search pack: every file matches")


if __name__ == "__main__":
    main()
