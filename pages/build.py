"""Build the static site for GitHub Pages (DESIGN §10 step 6) into _site/.

  uv run python -m pages.build                 # → _site/ (then serve it, e.g. python -m http.server -d _site)
  uv run python -m pages.build --out DIR --link   # symlink the index files instead of copying them (tests)
  uv run python -m pages.build --no-pack          # without the optional search pack
  uv run python -m pages.build --pack-url URL     # with the search pack downloaded from another folder URL
  uv run python -m pages.build --pack-dir .cache/pack/pack   # … served by the site itself (local testing)

By default the search pack is downloaded from where pages/publish_pack.py published it (Hugging Face, at a pinned
commit; "hosted" in pages/search_pack.json); before it is published, the site is built without it.

The site is the same web/ page in browser mode (`<html data-backend="browser">`): search runs in the browser with
web/engine/, nothing is sent anywhere. Next to it:
  data/manifest.json, data/{open,closed}/   the search index (one bundle per status shard, DESIGN §10)
  data/suggestions.json                     condition and treatment names for the fields, and the official CTIS
                                            Greek → English condition names (core/conditions.py)
  data/lexicon.json                         every word list the engine needs, exported from the Python modules so
                                            both engines use the same data (stopwords, biomarkers, negation
                                            triggers, glossary, city dictionary, search constants)
With the search pack (DESIGN §10 step 6c):
  pack.json                                 pages/search_pack.json (every file's size and SHA-256, from
                                            pages/pack.py) plus where the files are downloaded from
  vendor/transformers/                      the runtime that runs the models: Transformers.js 3.7.6 (Apache-2.0)
                                            with ONNX Runtime Web (MIT), the npm release checked against the
                                            registry's sha512, files copied unchanged
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import shutil
import tarfile
import urllib.request
from pathlib import Path

from api.app import PHASES
from core import glossary, negation, search, text
from core.conditions import suggestions
from ingest import regions

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SITE = ROOT / "_site"
SHARD_FILES = ("trials.json", "chunks.json", "bm25.json", "vectors.i8", "scales.f32")
PACK_MANIFEST = ROOT / "pages" / "search_pack.json"
VENDOR_CACHE = ROOT / ".cache" / "vendor"
RUNTIME = {  # npm release; integrity as the registry publishes it (dist.integrity)
    "url": "https://registry.npmjs.org/@huggingface/transformers/-/transformers-3.7.6.tgz",
    "integrity": "sha512-OYlIRY8vj8r/pNx2CdXcDHz4KqpEC+bUMKzdVW5Dx//gp4XRmK+/g8as0h3cssRQYT0vG1A6VCfZy8SV0F4RDQ==",
    "files": {  # in the tarball → vendor/transformers/
        "package/dist/transformers.min.js": "transformers.min.js",
        # ONNX Runtime Web 1.22.0-dev.20250409-89f8206ba4, identical to that npm release's files
        "package/dist/ort-wasm-simd-threaded.jsep.mjs": "ort-wasm-simd-threaded.jsep.mjs",
        "package/dist/ort-wasm-simd-threaded.jsep.wasm": "ort-wasm-simd-threaded.jsep.wasm",
        "package/LICENSE": "LICENSE",
    },
}
RUNTIME_NOTICE = """# Search pack runtime

Copied unchanged from the npm release @huggingface/transformers 3.7.6 (pages/build.py checks its sha512).

- transformers.min.js: Transformers.js by Hugging Face, Apache License 2.0 (LICENSE in this folder). It includes
  ONNX Runtime Web.
- ort-wasm-simd-threaded.jsep.mjs, ort-wasm-simd-threaded.jsep.wasm: ONNX Runtime Web
  1.22.0-dev.20250409-89f8206ba4 by Microsoft, under the MIT License:

MIT License

Copyright (c) Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
# GitHub Pages can't send headers, so the policy goes in the page (frame-ancestors isn't allowed in a meta tag).
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; object-src 'none'")


def lexicon() -> dict:
    entries = glossary.load()
    return {
        "version": 1,
        "text": {"tokenizer_version": text.TOKENIZER_VERSION, "biomarkers": text.BIOMARKERS,
                 "stopwords": sorted(text.STOPWORDS)},
        "negation": {"pre_triggers": negation._PRE_TRIGGERS, "self_triggers": negation._SELF_TRIGGERS,
                     "pseudo_triggers": negation._PSEUDO_TRIGGERS, "terminators": sorted(negation._TERMINATORS),
                     "joiners": sorted(negation._JOINERS), "max_scope": negation._MAX_SCOPE},
        "glossary": {
            "order": sorted(entries, key=len, reverse=True),  # the regex alternation order (longest first)
            "entries": {k: [[e.greek, e.english, e.rule] for e in v] for k, v in entries.items()},
            "terms": [[[[s, any_end] for s, any_end in spec], en] for spec, en in glossary.term_specs()],
            "function_words": list(glossary.FUNCTION_WORDS),
        },
        "regions": {
            "names": regions.REGIONS,
            "greek_to_latin": {chr(k): v for k, v in regions._GREEK_TO_LATIN.items()},
            "noise": sorted(regions._NOISE), "region_words": regions._REGION_WORDS, "cities": regions._CITY,
            "city_phrases": list(regions._CITY_PHRASES.items()), "city_prefixes": regions._CITY_PREFIXES,
        },
        "search": {"rrf_k": search.RRF_K, "common_idf": search.COMMON_IDF, "stale_days": search.STALE_DAYS,
                   "open_statuses": list(search.OPEN_STATUSES), "phases": PHASES},
    }


def runtime(dest: Path) -> None:
    """The search pack's runtime into dest/ (downloaded once into .cache/vendor/)."""
    tgz = VENDOR_CACHE / RUNTIME["url"].rsplit("/", 1)[1]
    if not tgz.exists():
        req = urllib.request.Request(RUNTIME["url"], headers={"User-Agent": "ariadne-build"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        VENDOR_CACHE.mkdir(parents=True, exist_ok=True)
        tgz.write_bytes(data)
    data = tgz.read_bytes()
    algo, want = RUNTIME["integrity"].split("-", 1)
    if base64.b64encode(hashlib.new(algo, data).digest()).decode() != want:
        tgz.unlink()
        raise SystemExit(f"{tgz.name}: integrity check failed (deleted; run again to download it again)")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member, name in RUNTIME["files"].items():
            (dest / name).write_bytes(tar.extractfile(member).read())
    (dest / "NOTICE.md").write_text(RUNTIME_NOTICE)


def public_trials(trials: list[dict]) -> list[dict]:
    """The trial records as the public site shows them: no contact details (ingest/privacy.py: the registries' contact
    points are often named people, and nothing tells them apart). Sites keep their name, place and status; the
    detail view points to the official registry for contacts."""
    out = []
    for t in trials:
        t = dict(t)
        t["sites_gr"] = [{k: v for k, v in s.items() if not k.startswith("contact_")} for s in t.get("sites_gr") or []]
        t["contacts"] = []
        out.append(t)
    return out


def _place(src: Path, dst: Path, link: bool) -> None:
    if link:
        os.symlink(src.resolve(), dst)
    else:
        shutil.copyfile(src, dst)


def build(out: Path = SITE, index_dir: Path = search.INDEX_DIR, link: bool = False, pack_url: str | None = None,
          pack_dir: Path | None = None, pack: bool = True) -> Path:
    """pack_url: where the browser downloads the search pack (a folder URL, ending in /); pack_dir: a local
    pack/ folder (pages/pack.py) to serve from the site itself instead. Neither: the published pack, if any
    (pages/search_pack.json "hosted"). pack=False: the site has no search pack."""
    if out.exists() or out.is_symlink():
        shutil.rmtree(out)
    shutil.copytree(WEB, out)
    page = out / "index.html"
    html = page.read_text()
    for old, new in (('<html lang="el">', '<html lang="el" data-backend="browser">'),
                     ('<meta name="referrer" content="no-referrer">',
                      f'<meta name="referrer" content="no-referrer">\n  '
                      f'<meta http-equiv="Content-Security-Policy" content="{CSP}">')):
        if old not in html:
            raise SystemExit(f"web/index.html changed: {old!r} not found")
        html = html.replace(old, new, 1)
    page.write_text(html)
    (out / ".nojekyll").write_text("")  # serve files as they are

    data = out / "data"
    data.mkdir()
    manifest = json.loads((index_dir / "manifest.json").read_text())
    for name, shard in manifest["shards"].items():
        shard.get("files", {}).pop("vectors.f32", None)
        (data / name).mkdir()
        for f in SHARD_FILES:
            if f == "trials.json":  # rewritten without named people, never linked
                body = json.dumps(public_trials(json.loads((index_dir / name / f).read_text())), ensure_ascii=False)
                (data / name / f).write_text(body)
                shard.setdefault("files", {})[f] = (data / name / f).stat().st_size
            else:
                _place(index_dir / name / f, data / name / f, link)
    (data / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    (data / "lexicon.json").write_text(json.dumps(lexicon(), ensure_ascii=False))
    ix = search.SearchIndex(index_dir)
    all_trials = [t for name in manifest["shards"] for t in ix.shard(name).trials]
    (data / "suggestions.json").write_text(json.dumps(suggestions(ix.shard("open").trials, all_trials),
                                                      ensure_ascii=False))
    pack = json.loads(PACK_MANIFEST.read_text()) if pack else {}
    pack_url = pack_url or (None if pack_dir else pack.get("hosted", {}).get("base_url"))
    if pack and (pack_url or pack_dir):
        if pack_dir:
            for f in pack["files"]:
                src = pack_dir / f["path"]
                if src.stat().st_size != f["bytes"]:
                    raise SystemExit(f"{src}: not the file in {PACK_MANIFEST.name} (run pages/pack.py)")
                (out / "pack" / f["path"]).parent.mkdir(parents=True, exist_ok=True)
                _place(src, out / "pack" / f["path"], link)
            pack["base_url"] = "pack/"
        else:
            if not pack_url.startswith("https://") or not pack_url.endswith("/"):
                raise SystemExit("--pack-url: an https:// folder URL ending in /")
            pack["base_url"] = pack_url
        (out / "pack.json").write_text(json.dumps(pack, indent=1))
        runtime(out / "vendor" / "transformers")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=SITE)
    ap.add_argument("--link", action="store_true", help="symlink the index files (for tests; don't deploy)")
    ap.add_argument("--pack-url", help="with the search pack, downloaded from this folder URL")
    ap.add_argument("--pack-dir", type=Path, help="with the search pack, served from this local pack/ folder")
    ap.add_argument("--no-pack", action="store_true", help="without the search pack")
    a = ap.parse_args()
    out = build(a.out, link=a.link, pack_url=a.pack_url, pack_dir=a.pack_dir, pack=not a.no_pack)
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    where = json.loads((out / "pack.json").read_text())["base_url"] if (out / "pack.json").exists() else None
    print(f"built {out} ({size / 1e6:.1f} MB); search pack: {where or 'none'}")


if __name__ == "__main__":
    main()
