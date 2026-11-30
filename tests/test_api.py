import json
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import locales
from api.app import create_app
from api.simplify import trial_text
from core.search import Notice, Result, SearchResponse
from core.translate import OllamaUnavailable

ROOT = Path(__file__).resolve().parent.parent
TRIAL = {"trial_id": "NCT01", "nct_id": "NCT01", "brief_title_en": "Drug X in HER2-negative breast cancer",
         "title_en": "A phase 3 study of drug X", "title_el": None, "summary_en": "Tests drug X.", "summary_el": None,
         "conditions_en": ["Breast Cancer"], "phase": ["3"], "study_type": "INTERVENTIONAL", "status_tag": "recruiting",
         "sex": "female", "min_age_years": 18.0, "max_age_years": None, "inclusion_en": ["HER2-negative"],
         "exclusion_en": ["Brain metastases"], "interventions": ["Drug X"], "last_updated": "2026-11-01",
         "sites_gr": [{"name": "Hospital", "city": "Thessaloniki", "regions": ["central_macedonia"]}],
         "sources": ["ctgov"], "urls": {"ctgov": "https://clinicaltrials.gov/study/NCT01"}}
DESCRIPTION = "Η μητέρα μου είναι 68 χρονών, καρκίνος μαστού, χωρίς εγκεφαλικές μεταστάσεις. Μένουμε στη Θεσσαλονίκη."
LLM_REPLY = {"text_en": "My mother is 68, breast cancer, no brain metastases. We live in Thessaloniki.", "age": 68,
             "sex": "female", "conditions": ["breast cancer"], "biomarkers": ["HER2-negative"], "stage": None,
             "ecog": None, "prior_treatments": ["letrozole"], "prior_lines": None, "negated": ["brain metastases"]}


TRIAL_GR = {"trial_id": "2024-500001-01-00", "conditions_en": ["Ewing Sarcoma"],
            "conditions_el": ["Σάρκωμα Ewing (ΣΕ)"], "interventions": ["Drug: Daratumumab", "Placebo"]}


class StubShard:
    def __init__(self, trials):
        self.trials = trials


class StubIndex:
    manifest = {"data_fetched_at": {"ctgov": "2026-11-26T22:00:00", "ctis": "2026-11-26T22:30:00"},
                "shards": {"open": {"trials": 1}, "closed": {"trials": 0}}}

    def shard(self, name):
        return StubShard([TRIAL, TRIAL_GR] if name == "open" else [])

    def __init__(self):
        self.calls = []

    def data_freshness(self):
        return "2026-11-26", False

    def trial(self, tid):
        return TRIAL if tid == "NCT01" else None

    def search(self, queries, filters, n, negated, warn_terms, **kw):
        self.calls.append({"queries": queries, "filters": filters, "negated": negated, "warn_terms": warn_terms})
        r = Result(TRIAL, 0.03, 1, 2, "inclusion #1", ["HER2-negative"], [],
                   [Notice("exclusion_mention", "letrozole", "Prior letrozole")])
        return SearchResponse([r], 1, "2026-11-26", False, negated)


class StubModels:
    MODEL = "qwen3.5:4b"

    def __init__(self):
        self.deleted = False

    def status(self):
        return {"model": self.MODEL, "running": True, "installed": True, "download_gb": 4.0, "opus_mt_gb": 0.6}

    def opus_mt_cached(self):
        return True

    def pull(self):
        yield {"status": "pulling manifest"}
        yield {"status": "downloading", "digest": "sha256:a", "total": 10, "completed": 5}
        yield {"status": "success"}

    def delete(self):
        self.deleted = True
        return True


@pytest.fixture
def setup():
    index, models, calls = StubIndex(), StubModels(), {"simplify": 0}

    def simplify_call(system, user):
        calls["simplify"] += 1
        return json.dumps({"what_is_tested": "Drug X.", "who_it_is_for": "Women with breast cancer.",
                           "what_taking_part_involves": "Tablets."})

    app = create_app(index=index, llm=lambda *a: json.dumps(LLM_REPLY), translate=lambda t: "translated",
                     simplify_call=simplify_call, model_ops=models)
    client = TestClient(app, base_url="http://127.0.0.1")
    return client, index, models, calls


def test_status(setup):
    client, *_ = setup
    s = client.get("/api/status").json()
    assert s["data_last_updated"] == "2026-11-26" and s["llm"]["installed"] and "attica" in s["regions"]
    assert s["phases"] == ["early_1", "1", "2", "3", "4"]


def test_parse_with_llm_and_regex_fields(setup):
    client, *_ = setup
    r = client.post("/api/parse", json={"text": DESCRIPTION, "use_llm": True}).json()
    assert r["mode"] == "llm" and r["fallback"] is None and r["language"] == "el"
    p = r["profile"]
    assert p["age"] == 68 and p["sex"] == "female" and p["region"] == "central_macedonia"
    assert r["sources"]["age"] == "regex" and r["sources"]["conditions"] == "llm"


def test_parse_falls_back_when_ollama_is_down():
    def down(*a):
        raise OllamaUnavailable("not running")

    client = TestClient(create_app(index=StubIndex(), llm=down, translate=lambda t: "68 years old, breast cancer",
                                   model_ops=StubModels()), base_url="http://127.0.0.1")
    r = client.post("/api/parse", json={"text": DESCRIPTION, "use_llm": True}).json()
    assert r["mode"] == "no-llm" and r["fallback"] == "unavailable" and r["profile"]["text_en"].startswith("68")


def test_search_uses_confirmed_fields(setup):
    client, index, *_ = setup
    body = {**LLM_REPLY, "regions": ["central_macedonia", "atlantis"], "phases": ["3", "9"]}
    r = client.post("/api/search", json=body).json()
    call = index.calls[-1]
    assert "brain" not in call["queries"][0]  # negated finding removed from the text
    assert "breast cancer" in call["queries"] and "HER2-negative" in call["queries"]  # "both" strategy
    f = call["filters"]
    assert f.age == 68 and f.sex == "female" and f.regions == ["central_macedonia"] and f.phases == ["3"]
    assert call["warn_terms"] == ["breast cancer", "HER2-negative", "letrozole"]
    assert call["negated"] == ["brain metastases"]
    c = r["results"][0]
    assert c["trial_id"] == "NCT01" and c["regions"] == ["central_macedonia"] and c["notices"][0]["term"] == "letrozole"
    assert client.post("/api/search", json={"text_en": " "}).status_code == 400


def test_trial_and_simplify_cached(setup):
    client, _, _, calls = setup
    assert client.get("/api/trial/NCT01").json()["nct_id"] == "NCT01"
    assert client.get("/api/trial/NCT99").status_code == 404
    for _ in range(2):
        s = client.post("/api/simplify", json={"trial_id": "NCT01", "lang": "el"}).json()
    assert s["who_it_is_for"].startswith("Women") and calls["simplify"] == 1


def test_simplify_unavailable():
    def down(system, user):
        raise OllamaUnavailable("down")

    client = TestClient(create_app(index=StubIndex(), simplify_call=down, model_ops=StubModels()),
                        base_url="http://127.0.0.1")
    r = client.post("/api/simplify", json={"trial_id": "NCT01"})
    assert r.status_code == 503 and r.json()["detail"] == "llm_unavailable"


def test_simplify_prompt_uses_registry_text_only():
    text = trial_text(TRIAL)
    assert "Drug X" in text and "Brain metastases" in text and "18 and over" in text


def test_model_pull_streams_and_delete(setup):
    client, _, models, _ = setup
    lines = client.post("/api/model/pull", json={}).text.strip().splitlines()
    assert json.loads(lines[-1]) == {"status": "success"} and len(lines) == 3
    assert client.request("DELETE", "/api/model", json={}).status_code == 200 and models.deleted


def test_security_headers_and_guards(setup):
    client, *_ = setup
    r = client.get("/api/status")
    assert r.headers["cache-control"] == "no-store" and "form-action 'none'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"] == "no-referrer"
    # a cross-site form post (text/plain, no preflight) is refused
    assert client.post("/api/parse", content=b"text=x", headers={"content-type": "text/plain"}).status_code == 415
    # DNS rebinding: requests for another host name are refused
    assert TestClient(client.app, base_url="http://evil.example").get("/api/status").status_code == 400
    assert client.get("/").status_code == 200 and "<form" not in client.get("/").text


def test_description_never_logged(setup, caplog):
    client, *_ = setup
    with caplog.at_level(logging.DEBUG):
        p = client.post("/api/parse", json={"text": DESCRIPTION, "use_llm": True}).json()["profile"]
        client.post("/api/search", json=p)
    for needle in ("μητέρα", "Θεσσαλονίκη", "brain metastases"):
        assert needle not in caplog.text


# --- UI strings ---


def test_locale_files_match_strings_table():
    built = locales.build()
    for lang in ("en", "el"):
        assert json.loads((locales.LOCALES / f"{lang}.json").read_text()) == built[lang], "run: python -m api.locales"


def test_every_ui_key_is_defined_and_placeholders_match():
    defined = {k for k, *_ in locales.load()}
    js = (ROOT / "web" / "app.js").read_text()
    html = (ROOT / "web" / "index.html").read_text()
    used = set(re.findall(r"\bt\('([a-z0-9_.]+)'", js)) | set(re.findall(r'data-i18n(?:-[a-z]+)?="([a-z0-9_.]+)"', html))
    assert used <= defined, sorted(used - defined)
    for key, en, el, _ in locales.load():
        assert set(re.findall(r"\{\w+\}", en)) == set(re.findall(r"\{\w+\}", el)), key


def test_page_never_passes_lists_or_nulls_to_replace_children():
    """replaceChildren prints a list as "[object HTMLParagraphElement]" and null as "null": use fill() for those."""
    js = (ROOT / "web" / "app.js").read_text()
    for args in re.findall(r"\.replaceChildren\(([^\n]*)", js):
        assert args.startswith((")", "h(", "...")), args


def test_banner_links_are_placeholders_in_both_languages():
    rows = {k: (en, el) for k, en, el, _ in locales.load()}
    en, el = rows["notice.not_advice"]
    assert "{ctgov}" in en and "{ctis}" in en and "{ctgov}" in el and "{ctis}" in el and "<" not in en + el


def test_suggestions_and_field_conversion(setup):
    client, *_ = setup
    s = client.get("/api/suggestions").json()
    assert ["Σάρκωμα Ewing (ΣΕ)", 1, "Ewing Sarcoma"] in s["conditions"] and ["Breast Cancer", 1, None] in s["conditions"]
    assert [x[0] for x in s["treatments"]] == ["Daratumumab", "Drug X"]  # type prefix dropped, no placebo
    conv = lambda text: client.post("/api/convert", json={"text": text}).json()
    # official CTIS name, other grammatical form; the reviewed glossary comes first
    assert conv("σαρκώματος Ewing") == {"text": "Ewing Sarcoma", "applied": ["σαρκώματος Ewing → Ewing Sarcoma"],
                                       "changed": True, "method": "glossary"}
    assert conv("ΣΔ2")["text"] == "type 2 diabetes"
    assert conv("breast cancer")["changed"] is False
    assert conv("κάτι εντελώς άγνωστο") == {"text": "translated", "applied": [], "changed": True, "method": "opus-mt"}
    assert client.post("/api/convert", json={"text": "x" * 501}).status_code == 422
