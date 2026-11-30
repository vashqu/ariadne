"""The browser engine (web/engine/) must give exactly the Python results (DESIGN §10 step 6).

Runs pages/parity.py (Python's answers for ~300 descriptions, 450 searches, every criterion of the open trials and
every word of the index), then tests/js/parity.mjs with Node on the built site's data. ~40 s; skip with
`-m "not parity"`. Needs Node and data/index/.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.search import INDEX_DIR, SearchIndex
from pages import build, parity

ROOT = Path(__file__).resolve().parent.parent
pytestmark = [
    pytest.mark.parity,
    pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed"),
    pytest.mark.skipif(not (INDEX_DIR / "manifest.json").exists(), reason="no search index (python -m index)"),
]


def test_javascript_engine_matches_python(tmp_path):
    site = build.build(tmp_path / "site", link=True)
    fixture = tmp_path / "parity.json"
    fixture.write_text(json.dumps(parity.build(SearchIndex()), ensure_ascii=False))
    out = subprocess.run(["node", str(ROOT / "tests/js/parity.mjs"), str(site / "data"), str(fixture)],
                         capture_output=True, text=True, timeout=600)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    failed = {k: v for k, v in report["checks"].items() if v["failed"]}
    assert not failed, json.dumps({"failed": failed, "examples": report["mismatches"][:5]}, ensure_ascii=False)[:4000]
    # searches: 453 with the TREC topics (evals.trec.download), 328 without
    assert report["checks"]["search"]["total"] > 300 and report["checks"]["stem"]["total"] > 40000
