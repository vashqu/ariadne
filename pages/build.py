"""Build the static site for GitHub Pages (DESIGN §10 step 6) into _site/.

  uv run python -m pages.build                 # → _site/ (then serve it, e.g. python -m http.server -d _site)
  uv run python -m pages.build --out DIR --link   # symlink the index files instead of copying them (tests)

The site is the same web/ page in browser mode (`<html data-backend="browser">`): search runs in the browser with
web/engine/, nothing is sent anywhere. Next to it:
  data/manifest.json, data/{open,closed}/   the search index (one bundle per status shard, DESIGN §10)
  data/lexicon.json                         every word list the engine needs, exported from the Python modules so
                                            both engines use the same data (stopwords, biomarkers, negation
                                            triggers, glossary, city dictionary, search constants)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from api.app import PHASES
from core import glossary, negation, search, text
from ingest import regions

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SITE = ROOT / "_site"
SHARD_FILES = ("trials.json", "chunks.json", "bm25.json", "vectors.i8", "scales.f32")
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


def _place(src: Path, dst: Path, link: bool) -> None:
    if link:
        os.symlink(src.resolve(), dst)
    else:
        shutil.copyfile(src, dst)


def build(out: Path = SITE, index_dir: Path = search.INDEX_DIR, link: bool = False) -> Path:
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
            _place(index_dir / name / f, data / name / f, link)
    (data / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    (data / "lexicon.json").write_text(json.dumps(lexicon(), ensure_ascii=False))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=SITE)
    ap.add_argument("--link", action="store_true", help="symlink the index files (for tests; don't deploy)")
    a = ap.parse_args()
    out = build(a.out, link=a.link)
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"built {out} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
