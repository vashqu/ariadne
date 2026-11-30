"""Local web app (DESIGN §7–8): FastAPI on 127.0.0.1 + the plain HTML/JS frontend in web/.

The patient description only travels in POST bodies to this local server. It is never put in a URL, never logged
(the access log is off) and never stored: responses are `no-store`, and nothing is written to disk.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from core.conditions import compile_names, convert_field, suggestions
from core.demographics import is_greek
from core.glossary import expand, find
from core.parse import parse, profile_queries
from core.schema import PatientProfile
from core.search import OPEN_STATUSES, Filters, SearchIndex, default_warn_terms
from core.translate import OllamaUnavailable
from ingest.regions import REGIONS

from . import models
from .simplify import PROMPT_VERSION as SIMPLIFY_VERSION
from .simplify import simplify

WEB = Path(__file__).resolve().parent.parent / "web"
PHASES = ["early_1", "1", "2", "3", "4"]
HOSTS = ["127.0.0.1", "localhost"]

# Content-Security-Policy: everything from this server only; no forms (a form submit could put text in a URL).
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'")


class ParseIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    use_llm: bool = True


class SearchIn(BaseModel):
    text_en: str = Field("", max_length=40000)
    conditions: list[str] = []
    biomarkers: list[str] = []
    prior_treatments: list[str] = []
    negated: list[str] = []
    age: float | None = Field(None, ge=0, le=120)
    sex: Literal["male", "female"] | None = None
    regions: list[str] | None = None
    phases: list[str] | None = None
    include_closed: bool = False
    n: int = Field(20, ge=1, le=50)


class ConvertIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class SimplifyIn(BaseModel):
    trial_id: str = Field(max_length=64)
    lang: Literal["el", "en"] = "el"


def _short(s: str | None, n: int = 420) -> str | None:
    if not s:
        return None
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def card(r) -> dict:
    """One search result for the list view (the detail view fetches the full record)."""
    t = r.trial
    return {
        "trial_id": t["trial_id"],
        "title_en": t.get("brief_title_en") or t.get("title_en"), "title_el": t.get("title_el"),
        "summary_en": _short(t.get("summary_en")), "summary_el": _short(t.get("summary_el")),
        "conditions_en": t.get("conditions_en", [])[:5], "conditions_el": t.get("conditions_el", [])[:5],
        "phase": t.get("phase", []), "study_type": t.get("study_type"), "status_tag": t.get("status_tag"),
        "sex": t.get("sex", "all"), "min_age_years": t.get("min_age_years"), "max_age_years": t.get("max_age_years"),
        "regions": sorted({x for s in t.get("sites_gr", []) for x in s.get("regions") or []}),
        "sources": t.get("sources", []), "urls": t.get("urls", {}), "last_updated": t.get("last_updated"),
        "score": r.score, "bm25_rank": r.bm25_rank, "dense_rank": r.dense_rank, "best_chunk": r.best_chunk,
        "matched_terms": r.matched_terms, "flags": r.flags, "notices": [asdict(n) for n in r.notices],
    }


def run_search(index, body: SearchIn, use_dense: bool = True, qvecs=None) -> dict | None:
    """The /api/search response for a confirmed profile; None when there is nothing to search for. The static site's
    engine (web/engine/engine.js) returns the same JSON, without vectors unless the search pack is loaded."""
    profile = PatientProfile(text_en=body.text_en, conditions=body.conditions, biomarkers=body.biomarkers,
                             negated=body.negated)
    queries = profile_queries(profile, extra="both", negation="rule")
    if not queries:
        return None
    regions = [r for r in body.regions or [] if r in REGIONS] or None
    phases = [p for p in body.phases or [] if p in PHASES] or None
    statuses = OPEN_STATUSES + (("closed",) if body.include_closed else ())
    warn = list(dict.fromkeys(body.conditions + body.biomarkers + body.prior_treatments)) \
        or default_warn_terms(queries[:1])
    resp = index.search(queries, Filters(age=body.age, sex=body.sex, statuses=statuses, regions=regions,
                                         phases=phases),
                        n=body.n, negated=body.negated, warn_terms=warn, use_dense=use_dense, qvecs=qvecs)
    return {"results": [card(r) for r in resp.results], "total_candidates": resp.total_candidates,
            "data_last_updated": resp.data_last_updated, "data_stale": resp.data_stale, "queries": queries}


def _fallback(notes: list[str]) -> str | None:
    for note in notes:
        if note.startswith("LLM unavailable"):
            return "unavailable"
        if note.startswith("LLM returned invalid"):
            return "invalid"
        if note.startswith("LLM gave no translation"):
            return "no_translation"
    return None


def create_app(index=None, llm: Callable | None = None, translate: Callable | None = None,
               simplify_call: Callable | None = None, model_ops=models, warm: bool = False,
               hosts: list[str] = HOSTS) -> FastAPI:
    """`index`, `llm`, `translate`, `simplify_call` and `model_ops` can be replaced (tests use fakes)."""
    app = FastAPI(title="ARIADNE", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)  # blocks DNS-rebinding pages
    state = {"index": index}
    llm_lock, search_lock = threading.Lock(), threading.Lock()  # one Qwen request and one encoder at a time
    summaries: dict[tuple, dict] = {}

    def get_index():
        if state["index"] is None:
            state["index"] = SearchIndex()
        return state["index"]

    if warm:  # load the index and MedCPT in the background so the first search is quick
        def _warm():
            with search_lock:
                ix = get_index()
                ix.shard("open")
                ix.encoder.encode(["warm-up"])
        threading.Thread(target=_warm, daemon=True).start()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Cross-site pages can't call the API: JSON bodies need a CORS preflight, which this server never grants.
        if request.method in ("POST", "DELETE") and request.url.path.startswith("/api/") and \
                not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "application/json required"}, status_code=415)
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        return resp

    @app.get("/api/status")
    def status():
        ix = get_index()
        last, stale = ix.data_freshness()
        return {"data_last_updated": last, "data_stale": stale,
                "data_fetched_at": ix.manifest.get("data_fetched_at", {}),
                "trials": {name: s.get("trials") for name, s in ix.manifest.get("shards", {}).items()},
                "regions": REGIONS, "phases": PHASES,
                "llm": model_ops.status(), "opus_mt_cached": model_ops.opus_mt_cached()}

    @app.post("/api/parse")
    def parse_endpoint(body: ParseIn):
        if body.use_llm:
            with llm_lock:
                r = parse(body.text, use_llm=True, llm=llm, translate=translate)
        else:
            r = parse(body.text, use_llm=False, translate=translate)
        return {"profile": r.profile.model_dump(), "mode": r.mode, "language": r.language, "glossary": r.glossary,
                "sources": r.sources, "fallback": _fallback(r.notes) if body.use_llm else None}

    @app.post("/api/search")
    def search_endpoint(body: SearchIn):
        with search_lock:
            out = run_search(get_index(), body)
        if out is None:
            raise HTTPException(400, "nothing to search for")
        return out

    def get_suggestions():
        if "suggestions" not in state:
            ix = get_index()
            all_trials = [t for name in ix.manifest["shards"] for t in ix.shard(name).trials]
            state["suggestions"] = suggestions(ix.shard("open").trials, all_trials)
            state["names"] = compile_names(state["suggestions"]["names"])
        return state["suggestions"]

    @app.get("/api/suggestions")
    def suggestions_endpoint():
        return get_suggestions()

    @app.post("/api/convert")
    def convert_endpoint(body: ConvertIn):
        """Greek typed into a field → English: glossary + official CTIS names; if Greek words remain and Opus-MT is
        on this computer, Opus-MT translates the whole value instead."""
        get_suggestions()
        out = convert_field(body.text, state["names"])
        if is_greek(body.text) and is_greek(out["text"]) and (translate or model_ops.opus_mt_cached()):
            text = " ".join(body.text.split())
            from core.parse import _opus_translate
            with llm_lock:
                out = {"text": (translate or _opus_translate)(expand(text, find(text))).strip(" ."),
                       "applied": [], "changed": True, "method": "opus-mt"}
        return out

    @app.get("/api/trial/{trial_id}")
    def trial_endpoint(trial_id: str):
        t = get_index().trial(trial_id)
        if t is None:
            raise HTTPException(404, "trial not found")
        return t

    @app.post("/api/simplify")
    def simplify_endpoint(body: SimplifyIn):
        t = get_index().trial(body.trial_id)
        if t is None:
            raise HTTPException(404, "trial not found")
        key = (body.trial_id, t.get("last_updated"), body.lang, SIMPLIFY_VERSION)
        if key not in summaries:
            try:
                with llm_lock:
                    summaries[key] = simplify(t, body.lang, call=simplify_call).model_dump()
            except OllamaUnavailable:
                raise HTTPException(503, "llm_unavailable")
            except ValueError:
                raise HTTPException(502, "llm_invalid")
        return summaries[key]

    @app.post("/api/model/pull")
    def pull_endpoint():
        def events():
            for e in model_ops.pull():
                yield json.dumps(e) + "\n"
        return StreamingResponse(events(), media_type="application/x-ndjson")

    @app.delete("/api/model")
    def delete_endpoint():
        if not model_ops.delete():
            raise HTTPException(502, "delete_failed")
        return {"deleted": models.MODEL}

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
