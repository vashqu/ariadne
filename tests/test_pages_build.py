import json

import pytest

from core import glossary, negation, text
from core.search import INDEX_DIR
from pages import build

pytestmark = pytest.mark.skipif(not (INDEX_DIR / "manifest.json").exists(), reason="no search index")


def test_static_site(tmp_path):
    site = build.build(tmp_path / "site", link=True, pack=False)
    html = (site / "index.html").read_text()
    assert '<html lang="el" data-backend="browser">' in html
    assert 'http-equiv="Content-Security-Policy"' in html and "connect-src 'self'" in html and "<form" not in html
    assert (site / ".nojekyll").exists() and (site / "engine/engine.js").exists()
    assert (site / "vendor/snowball/COPYING").exists()
    for shard in ("open", "closed"):
        assert {p.name for p in (site / "data" / shard).iterdir()} == set(build.SHARD_FILES)  # no float32 vectors
        trials = json.loads((site / "data" / shard / "trials.json").read_text())  # no named people (ingest/privacy.py)
        assert not [s for t in trials for s in t["sites_gr"] if any(k.startswith("contact_") for k in s)]
        assert not [t for t in trials if t["contacts"]] and "@" not in json.dumps([t["sites_gr"] for t in trials])
    lex = json.loads((site / "data/lexicon.json").read_text())
    assert lex["text"]["biomarkers"] == text.BIOMARKERS and set(lex["text"]["stopwords"]) == text.STOPWORDS
    assert lex["negation"]["pre_triggers"] == negation._PRE_TRIGGERS
    assert lex["glossary"]["order"][0] == max(glossary.load(), key=len) and len(lex["glossary"]["terms"]) > 100


def test_local_page_stays_in_server_mode():
    html = (build.WEB / "index.html").read_text()
    assert "data-backend" not in html  # the local app talks to its own server


def test_search_pack_manifest():
    pack = json.loads(build.PACK_MANIFEST.read_text())
    assert pack["bytes"] == sum(f["bytes"] for f in pack["files"]) and len({f["path"] for f in pack["files"]}) == len(pack["files"])
    assert all(len(f["sha256"]) == 64 and not f["path"].startswith(("/", ".")) and ".." not in f["path"] for f in pack["files"])
    paths = {f["path"] for f in pack["files"]}
    for model in pack["models"].values():  # every model has its README (license, attribution, changes)
        assert f"{model['id']}/README.md" in paths
    assert not any(s in build.PACK_MANIFEST.read_text() for s in ("/Users/", "/home/", "/private/"))


@pytest.mark.skipif(not (build.VENDOR_CACHE / build.RUNTIME["url"].rsplit("/", 1)[1]).exists(),
                    reason="search pack runtime not downloaded (build once with --pack-url or --pack-dir)")
def test_static_site_with_search_pack(tmp_path):
    with pytest.raises(SystemExit):
        build.build(tmp_path / "bad", link=True, pack_url="http://example.org/pack")  # https and a folder only
    site = build.build(tmp_path / "site", link=True, pack_url="https://example.org/pack/")
    pack = json.loads((site / "pack.json").read_text())
    assert pack["base_url"] == "https://example.org/pack/"
    assert pack["files"] == json.loads(build.PACK_MANIFEST.read_text())["files"]
    vendor = site / "vendor/transformers"
    assert {p.name for p in vendor.iterdir()} == {*build.RUNTIME["files"].values(), "NOTICE.md"}
    assert "MIT License" in (vendor / "NOTICE.md").read_text() and "Apache License" in (vendor / "LICENSE").read_text()
    assert not (site / "pack").exists()  # files come from pack_url


@pytest.mark.skipif(not (build.VENDOR_CACHE / build.RUNTIME["url"].rsplit("/", 1)[1]).exists(),
                    reason="search pack runtime not downloaded (build once with --pack-url or --pack-dir)")
def test_static_site_uses_the_published_pack(tmp_path, monkeypatch):
    pack = json.loads(build.PACK_MANIFEST.read_text())
    pack["hosted"] = {"repo": "u/p", "revision": "abc", "base_url": "https://huggingface.co/u/p/resolve/abc/"}
    (tmp_path / "search_pack.json").write_text(json.dumps(pack))
    monkeypatch.setattr(build, "PACK_MANIFEST", tmp_path / "search_pack.json")
    site = build.build(tmp_path / "site", link=True)
    assert json.loads((site / "pack.json").read_text())["base_url"] == "https://huggingface.co/u/p/resolve/abc/"
    assert not (build.build(tmp_path / "site2", link=True, pack=False) / "pack.json").exists()


def test_static_site_without_search_pack(tmp_path):
    site = build.build(tmp_path / "site", link=True, pack=False)
    assert not (site / "pack.json").exists() and not (site / "vendor/transformers").exists()
