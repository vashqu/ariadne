import json

import pytest

from core import glossary, negation, text
from core.search import INDEX_DIR
from pages import build

pytestmark = pytest.mark.skipif(not (INDEX_DIR / "manifest.json").exists(), reason="no search index")


def test_static_site(tmp_path):
    site = build.build(tmp_path / "site", link=True)
    html = (site / "index.html").read_text()
    assert '<html lang="el" data-backend="browser">' in html
    assert 'http-equiv="Content-Security-Policy"' in html and "connect-src 'self'" in html and "<form" not in html
    assert (site / ".nojekyll").exists() and (site / "engine/engine.js").exists()
    assert (site / "vendor/snowball/COPYING").exists()
    for shard in ("open", "closed"):
        assert {p.name for p in (site / "data" / shard).iterdir()} == set(build.SHARD_FILES)  # no float32 vectors
    lex = json.loads((site / "data/lexicon.json").read_text())
    assert lex["text"]["biomarkers"] == text.BIOMARKERS and set(lex["text"]["stopwords"]) == text.STOPWORDS
    assert lex["negation"]["pre_triggers"] == negation._PRE_TRIGGERS
    assert lex["glossary"]["order"][0] == max(glossary.load(), key=len) and len(lex["glossary"]["terms"]) > 100


def test_local_page_stays_in_server_mode():
    html = (build.WEB / "index.html").read_text()
    assert "data-backend" not in html  # the local app talks to its own server
