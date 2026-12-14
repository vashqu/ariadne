"""The search pack end to end, in headless Chromium (DESIGN §10 step 6c). Needs the pack built by pages/pack.py
(.cache/pack/pack/) and Playwright; the models are served by the test's own local copy of the site:

  uv run --with playwright==1.65.2 --with onnxruntime pytest -m pack     (~3 min)
  ARIADNE_PACK_HOSTED=1 uv run --with playwright==1.65.2 --with onnxruntime pytest -m pack -k hosted
                                     (also downloads the published pack from Hugging Face, 414 MB; step 6d)

1. The browser's models give what was measured in Python (evals/run_browser.py): the translator's input ids equal
   MarianTokenizer's on every eval sentence and the Greek trial texts; the greedy translations are nearly always
   the 8-bit ONNX translations of the eval (WebAssembly rounds differently from native onnxruntime, which can
   change a word where two are nearly tied; the search quality of all 156 eval translations made in the browser
   is in the eval report); the MedCPT vectors equal onnxruntime's within the 8-bit model's own spread (it quantizes
   each batch's activations on the fly, so even in Python one query alone vs in a batch gives cosine ~0.998).
2. The page: the choice over the page on the first visit, the note, "Use for this visit", "Save in this
   browser", loading a saved pack, delete, "Not now", cancel, a corrupted file. And privacy: every request goes to the site itself (here: the test server), none
   carries the description, and "for this visit" leaves nothing in the browser's storage.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import signal
import subprocess
import threading
from pathlib import Path

import numpy as np
import pytest

from core.search import INDEX_DIR
from pages import build

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / ".cache" / "pack" / "pack"
EVALS = ROOT / "data" / "evals"
DESCRIPTION = ("Η μητέρα μου είναι 68 ετών και έχει καρκίνο του μαστού με μεταστάσεις στα οστά. "
               "Δεν έχει εγκεφαλικές μεταστάσεις. Μένουμε στη Θεσσαλονίκη.")
SECRET_WORDS = ["μητέρα", "Θεσσαλονίκη", "μαστού", "metastases", "mother"]

pytestmark = [
    pytest.mark.pack,
    pytest.mark.skipif(not (PACK / "Helsinki-NLP").exists(), reason="no search pack (run pages/pack.py)"),
    pytest.mark.skipif(not (INDEX_DIR / "manifest.json").exists(), reason="no search index"),
]
playwright = pytest.importorskip("playwright.sync_api")


class _Handler(http.server.SimpleHTTPRequestHandler):
    requests: list[str] = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        type(self).requests.append(self.path)
        super().do_GET()


@pytest.fixture(scope="module")
def site_url(tmp_path_factory):
    site = build.build(tmp_path_factory.mktemp("site") / "site", link=True, pack_dir=PACK)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Handler, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _page(browser, site_url, log, first_visit=False):
    ctx = browser.new_context()
    ctx.add_init_script("try { localStorage.setItem('lang', 'en'); } catch {}")  # the tests read the English labels
    if not first_visit:  # the choice over the page was made already
        ctx.add_init_script("try { localStorage.setItem('pack_intro', 'seen'); } catch {}")
    ctx.on("request", lambda r: log.append((r.url, r.post_data or "")))
    page = ctx.new_page()
    page.on("console", lambda m: log.append(("console:" + m.type, m.text)))
    page.on("pageerror", lambda e: log.append(("pageerror", str(e))))
    page.goto(site_url)
    page.wait_for_function("() => document.querySelector('#llm-button') && !document.querySelector('#llm-button').hidden")
    return ctx, page


def _check_privacy(log, site_url, hosts=()):
    """hosts: other places the page may fetch from (the published pack: Hugging Face and its download servers)."""
    from urllib.parse import urlsplit
    for url, body in log:
        if url.startswith(("console:", "pageerror")):
            assert "Content Security Policy" not in body and url != "pageerror", (url, body)
            continue
        host = urlsplit(url).hostname or ""
        assert (url.startswith(site_url) or url.startswith(("data:", "blob:"))
                or any(host == h or host.endswith("." + h) for h in hosts)), url
        for w in SECRET_WORDS:
            assert w not in url and w not in body, (w, url)


# --- 1. the models ---------------------------------------------------------------------------------

def test_browser_models_match_python(browser, site_url):
    from transformers import MarianTokenizer

    from evals import metrics
    from evals.run_browser import OnnxQueryEncoder

    inputs = json.loads((EVALS / "browser/inputs.json").read_text())
    expected = json.loads((EVALS / "translations/onnx-tc-big-el-en-q8-greedy.json").read_text())
    sentences = [s for v in inputs.values() for s in v]
    for name in ("open", "closed"):
        for t in json.loads((INDEX_DIR / name / "trials.json").read_text()):
            sentences += [t[k][:300] for k in ("title_el", "summary_el") if t.get(k)]
    tok = MarianTokenizer.from_pretrained(ROOT / ".cache/pack/src/Helsinki-NLP/opus-mt-tc-big-el-en")
    want_ids = [tok(s, truncation=True, max_length=512)["input_ids"] for s in sentences]
    sample = [k for k in inputs if k in expected][:25]
    queries = ["breast cancer with bone metastases", "HER2-negative metastatic breast cancer, no prior chemotherapy",
               "type 2 diabetes", "Η μητέρα μου έχει καρκίνο", "ECOG 1, stage IV non-small cell lung cancer, EGFR exon 19"]

    log: list = []
    ctx, page = _page(browser, site_url, log)
    got = page.evaluate("""async ({ sentences, descriptions, queries }) => {
      const { createPack } = await import('./engine/pack.js');
      const p = createPack();
      await p.load('session');
      const ids = await p.tokenize(sentences);
      const translations = [];
      for (const d of descriptions) translations.push((await p.translate(d)).join(' '));
      const vectors = (await p.encode(queries)).map((v) => Array.from(v));
      return { ids, translations, vectors };
    }""", {"sentences": sentences, "descriptions": [inputs[k] for k in sample], "queries": queries})
    ctx.close()

    bad = [(s, w, g) for s, w, g in zip(sentences, want_ids, got["ids"]) if w != g]
    assert not bad, f"{len(bad)} of {len(sentences)} tokenizations differ, e.g. {bad[:2]}"
    pairs = [(expected[k], got["translations"][i]) for i, k in enumerate(sample)]
    same = sum(a == b for a, b in pairs)
    close = metrics.mean(metrics.chrf(b, a) for a, b in pairs)
    assert same >= 0.7 * len(sample) and close >= 90, (same, close, [p for p in pairs if p[0] != p[1]][:3])
    ref = OnnxQueryEncoder(PACK / "ncbi/MedCPT-Query-Encoder/onnx/model_quantized.onnx").encode(queries)
    vecs = np.array(got["vectors"], dtype=np.float32)
    cos = (vecs * ref).sum(1) / np.linalg.norm(vecs, axis=1) / np.linalg.norm(ref, axis=1)
    assert cos.min() > 0.995, cos
    _check_privacy(log, site_url)


# --- 2. the page ------------------------------------------------------------------------------------

def _analyse(page, text=DESCRIPTION):
    page.fill("#description", text)
    page.click("#analyse")
    page.wait_for_function("() => document.querySelector('#analyse-status').textContent === ''")


def _cache_files(page) -> int:
    return page.evaluate("""async () => (await caches.has('ariadne-search-pack'))
      ? (await (await caches.open('ariadne-search-pack')).keys()).length : 0""")


def test_first_visit_choice(browser, site_url):
    log: list = []
    ctx = browser.new_context()
    ctx.add_init_script("try { localStorage.setItem('lang', 'en'); } catch {}")
    ctx.on("request", lambda r: log.append((r.url, r.post_data or "")))
    page = ctx.new_page()
    page.goto(site_url)
    dialog = page.locator("#llm-dialog")
    dialog.wait_for(state="visible")
    assert "AI Natural Language Search Option" in dialog.text_content() and "414 MB" in dialog.text_content()
    assert dialog.get_by_role("button", name="Close").count() == 0  # "Not now" is the way out
    dialog.get_by_role("button", name="Not now").click()
    assert not dialog.is_visible()
    page.reload()
    page.wait_for_function("() => !document.querySelector('#llm-button').hidden")
    page.wait_for_timeout(500)
    assert not dialog.is_visible()  # asked once only
    ctx.close()

    # a new visitor who chooses "Use for this visit" right away
    ctx = browser.new_context()
    ctx.add_init_script("try { localStorage.setItem('lang', 'en'); } catch {}")
    ctx.on("request", lambda r: log.append((r.url, r.post_data or "")))
    page = ctx.new_page()
    page.goto(site_url)
    dialog = page.locator("#llm-dialog")
    dialog.get_by_role("button", name="Use for this visit").click()
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    dialog.get_by_role("button", name="Close").click()
    _analyse(page)
    assert "My mother" in page.input_value("#text-en")
    assert _cache_files(page) == 0
    ctx.close()
    _check_privacy(log, site_url)


def test_use_for_this_visit(browser, site_url):
    log: list = []
    ctx, page = _page(browser, site_url, log)
    assert "not downloaded" in page.text_content("#llm-button")
    _analyse(page)
    note = page.locator("#pack-note")
    assert note.is_visible() and "414 MB" in note.text_content()
    assert "breast cancer" in page.input_value("#text-en")  # the glossary's everyday terms, before the pack
    note.get_by_role("button", name="Use for this visit").click()
    # once loaded, the description is analysed again with the translator
    page.wait_for_function("() => /My mother/.test(document.querySelector('#text-en')?.value || '')", timeout=120_000)
    assert not note.is_visible()
    assert ": on" in page.text_content("#llm-button")
    assert "machine translation" in page.text_content("#step-review")
    page.click("#search")
    page.wait_for_selector("#results .card", timeout=60_000)
    assert page.locator("#results .card").count() > 0
    assert _cache_files(page) == 0  # nothing kept
    ctx.close()
    _check_privacy(log, site_url)


def test_save_load_and_delete(browser, site_url):
    log: list = []
    ctx, page = _page(browser, site_url, log)
    page.click("#llm-button")
    dialog = page.locator("#llm-dialog")
    dialog.get_by_role("button", name="Save in this browser").click()
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    assert "Saved in this browser" in dialog.text_content()
    assert _cache_files(page) == len(json.loads((ROOT / "pages/search_pack.json").read_text())["files"])

    # next visit: the saved pack loads without downloading anything
    _Handler.requests.clear()
    page.reload()
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    assert not [r for r in _Handler.requests if r.startswith("/pack/")], "the saved pack was downloaded again"
    _analyse(page)
    assert "My mother" in page.input_value("#text-en")
    assert not page.locator("#pack-note").is_visible()

    page.once("dialog", lambda d: d.accept())
    page.click("#llm-button")
    dialog.get_by_role("button", name="Delete the AI models from this browser").click()
    page.wait_for_function("() => /not downloaded/.test(document.querySelector('#llm-button').textContent)")
    assert _cache_files(page) == 0
    ctx.close()
    _check_privacy(log, site_url)


def test_not_now_is_remembered(browser, site_url):
    log: list = []
    ctx, page = _page(browser, site_url, log)
    _analyse(page)
    page.locator("#pack-note").get_by_role("button", name="Not now").click()
    assert not page.locator("#pack-note").is_visible()
    page.reload()
    page.wait_for_function("() => !document.querySelector('#llm-button').hidden")
    _analyse(page)
    assert not page.locator("#pack-note").is_visible()
    assert "not downloaded" in page.text_content("#llm-button")  # still reachable from the button
    ctx.close()
    _check_privacy(log, site_url)


def test_cancel_and_corrupted_file(browser, site_url):
    log: list = []
    ctx, page = _page(browser, site_url, log)
    release = threading.Event()

    def slow(route):  # hold the big file until the test cancels
        release.wait(30)
        route.continue_()

    ctx.route("**/pack/**/decoder_model_merged_quantized.onnx", slow)
    _analyse(page)
    note = page.locator("#pack-note")
    note.get_by_role("button", name="Use for this visit").click()
    note.get_by_role("button", name="Cancel").click()
    release.set()
    page.wait_for_function("() => /cancelled/.test(document.querySelector('#pack-note').textContent)", timeout=60_000)
    assert "not downloaded" in page.text_content("#llm-button")
    ctx.unroute("**/pack/**/decoder_model_merged_quantized.onnx")

    # a file that isn't the published one is refused, and nothing is used
    def tampered(route):
        resp = route.fetch()
        body = bytearray(resp.body())
        body[0] ^= 1
        route.fulfill(response=resp, body=bytes(body))

    ctx.route("**/pack/**/config.json", tampered)
    note.get_by_role("button", name="Save in this browser").click()
    page.wait_for_function("() => /checksum/.test(document.querySelector('#pack-note').textContent)",
                           timeout=60_000)
    assert _cache_files(page) == 0
    assert "not downloaded" in page.text_content("#llm-button")
    ctx.close()
    _check_privacy(log, site_url)


# Memory: iOS reloads a tab that uses too much (GitHub issue: the page reloaded on search, then the pack downloaded
# again). WebAssembly memory never shrinks, so its size is the high-water mark. Measured 2026-12-14 in Chromium and
# WebKit: 977 MB after loading and 1,173 MB after translating with single-file models, 592 / 829 MB with the weights
# in separate files (pages/pack.py split_weights) and one model at a time (pack-worker.js).
WASM_HOOK = """() => { if (self.__mems) return; self.__mems = [];
  WebAssembly.Memory = new Proxy(WebAssembly.Memory, { construct(t, a) { const m = new t(...a); self.__mems.push(m); return m; } }); }"""


def test_memory(browser, site_url):
    log: list = []
    ctx, page = _page(browser, site_url, log)
    workers = []
    page.on("worker", lambda w: (workers.append(w), w.evaluate(WASM_HOOK)))
    wasm_mb = lambda: max(x for w in workers for x in w.evaluate(  # noqa: E731
        "() => (self.__mems || []).map((m) => m.buffer.byteLength / 1e6)") or [0])
    page.click("#llm-button")
    dialog = page.locator("#llm-dialog")
    dialog.get_by_role("button", name="Use for this visit").click()
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    dialog.get_by_role("button", name="Close").click()
    after_load = wasm_mb()
    _analyse(page)
    assert "My mother" in page.input_value("#text-en")
    after_translating = wasm_mb()
    ctx.close()
    assert 0 < after_load < 700 and after_translating < 900, (after_load, after_translating)


def _flag(page, key):
    return page.evaluate(f"() => localStorage.getItem('{key}')")


def _kill_renderers() -> None:
    """SIGKILL this test's Chromium page processes (only ours: the user's own browser is left alone)."""
    rows = [r.split(None, 2) for r in subprocess.run(["ps", "-A", "-o", "pid=,ppid=,command="],
                                                     capture_output=True, text=True, check=True).stdout.splitlines()]
    ours, found = {os.getpid()}, True
    while found:
        found = False
        for pid, ppid, _ in rows:
            if int(ppid) in ours and int(pid) not in ours:
                ours.add(int(pid)); found = True
    killed = [int(pid) for pid, _, cmd in rows if int(pid) in ours and "--type=renderer" in cmd]
    assert killed, "no Chromium page process found"
    for pid in killed:
        os.kill(pid, signal.SIGKILL)


@pytest.mark.skipif(os.name != "posix", reason="ends the page process with ps and SIGKILL")
def test_page_ended_with_the_models_loaded(browser, site_url):
    """iOS ends a tab that uses too much memory and reloads it. A normal reload isn't that; a crash is."""
    log: list = []
    ctx, page = _page(browser, site_url, log)
    page.click("#llm-button")
    dialog = page.locator("#llm-dialog")
    dialog.get_by_role("button", name="Save in this browser").click()
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    assert _flag(page, "pack_running")
    page.reload()  # normal: the saved pack starts again by itself, no notice
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    assert not dialog.is_visible() and _flag(page, "pack_memory") is None

    _kill_renderers()  # as iOS does: the tab's process ends with the models in memory, no pagehide
    page = ctx.new_page()
    page.goto(site_url)
    dialog = page.locator("#llm-dialog")
    dialog.wait_for(state="visible")
    assert "doesn't have enough memory" in dialog.text_content()
    page.wait_for_timeout(1500)
    assert "off" in page.text_content("#llm-button")  # the saved pack didn't start by itself
    assert _flag(page, "pack_memory") == "low" and _flag(page, "pack_running") is None

    page.reload()  # later visits: still not by itself, and why
    page.wait_for_function("() => !document.querySelector('#llm-button').hidden")
    page.wait_for_timeout(1500)
    assert "off" in page.text_content("#llm-button") and not page.locator("#llm-dialog").is_visible()
    page.click("#llm-button")
    dialog = page.locator("#llm-dialog")
    assert "no longer start by themselves" in dialog.text_content()
    dialog.get_by_label("Use AI natural language search").check()  # trying again: it works, so the device is fine
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    page.reload()
    page.wait_for_function("() => /: on/.test(document.querySelector('#llm-button').textContent)", timeout=120_000)
    assert _flag(page, "pack_memory") is None
    page.once("dialog", lambda d: d.accept())
    page.click("#llm-button")
    page.locator("#llm-dialog").get_by_role("button", name="Delete the AI models from this browser").click()
    page.wait_for_function("() => /not downloaded/.test(document.querySelector('#llm-button').textContent)")
    ctx.close()
    _check_privacy(log, site_url)


def test_ios_warning(browser, site_url):
    ua = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "CriOS/131.0 Mobile/15E148 Safari/604.1")
    for agent, shown in ((ua, True), (None, False)):
        ctx = browser.new_context(**({"user_agent": agent} if agent else {}))
        ctx.add_init_script("try { localStorage.setItem('lang', 'en'); } catch {}")
        page = ctx.new_page()
        page.goto(site_url)
        dialog = page.locator("#llm-dialog")
        dialog.wait_for(state="visible")
        assert ("On iPhone and iPad" in dialog.text_content()) == shown
        ctx.close()


# --- 3. the published pack (step 6d) ---------------------------------------------------------------

HOSTED = json.loads((ROOT / "pages/search_pack.json").read_text()).get("hosted")


@pytest.mark.skipif(not HOSTED or os.environ.get("ARIADNE_PACK_HOSTED") != "1",
                    reason="set ARIADNE_PACK_HOSTED=1 to download the published pack (414 MB)")
def test_hosted_pack(browser, tmp_path):
    site = build.build(tmp_path / "site", link=True)  # the default: the published pack
    assert json.loads((site / "pack.json").read_text())["base_url"] == HOSTED["base_url"]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Handler, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        log: list = []
        ctx, page = _page(browser, url, log)
        _analyse(page)
        page.locator("#pack-note").get_by_role("button", name="Use for this visit").click()
        page.wait_for_function("() => /My mother/.test(document.querySelector('#text-en')?.value || '')",
                               timeout=600_000)
        assert _cache_files(page) == 0
        ctx.close()
        from urllib.parse import urlsplit
        pack_requests = [u for u, _ in log if urlsplit(u).hostname == "huggingface.co"]  # then its CDN
        # /<repo>/resolve/<commit>/… and, for small files, its redirect /api/resolve-cache/models/<repo>/<commit>/…
        bad = [u for u in pack_requests if f"/{HOSTED['revision']}/" not in u]
        assert pack_requests and not bad, bad[:3]
        _check_privacy(log, url, hosts=("huggingface.co", "hf.co"))
    finally:
        server.shutdown()
