# Clinical Trial Searcher — Design

A local, privacy-first tool that matches a patient description (written in Greek or English) to clinical trials running in Greece. Anyone can clone it and run it for free. A later version will run entirely in the browser on GitHub Pages.

> Not medical advice. Results are candidates to discuss with a doctor. The official registry is always the source of truth.

---

## 1. Goals

- Describe a patient in natural language (Greek or English) and get trials in Greece they might qualify for.
- **Free to run:** no paid APIs. Everything runs locally: small open models, SQLite, local vector search.
- **Private:** the patient description never leaves the device.
- Works without an LLM. An LLM is an optional helper that pre-fills the search form.
- Built so it can move to a static site (GitHub Pages) later without redesigning anything.

## 2. Data sources

There is no Greek national trial registry or API. Since 31 Jan 2023 all new Greek trials are submitted through the EU's CTIS. We combine two sources, both filtered to trials with a site in Greece:

| | ClinicalTrials.gov API v2 | EU CTIS (euclinicaltrials.eu) |
|---|---|---|
| Access | Official, documented REST API | Public JSON API, **undocumented** (can change) |
| Greece filter | `query.locn=Greece` | `searchCriteria.msc=[300]` (300 = ISO 3166 numeric code for Greece) |
| Eligibility | One free-text block (split by us into inclusion and exclusion) | Separate numbered inclusion and exclusion lists |
| Greek text | No | Often has Greek translations (title, criteria) |
| Age / sex | Exact min/max age, sex | Age bands, male/female flags |

**Merging duplicates:** many trials are in both registries. We link records using cross-referenced IDs (ClinicalTrials.gov secondary IDs often contain the EU CT number or EudraCT number, and CTIS records sometimes list the NCT ID). A merged trial keeps both IDs and both registry links.

One study can have several EU applications sharing one NCT ID (e.g. platform sub-studies). Only one is linked to the ClinicalTrials.gov record. The others stay separate trials, keyed by their EU CT number.

`query.locn=Greece` also matches Greece, New York, so ClinicalTrials.gov results are post-filtered on each site's `country`.

**Status tag:** each registry's status is mapped to one tag: `recruiting`, `not_yet_recruiting` or `closed`. All three are stored and shown. The default search filter is recruiting + not yet recruiting.
- Status uses the **Greek site level** when available: Greek site status on ClinicalTrials.gov, the Greece Part II status on CTIS. A trial recruiting worldwide but finished in Greece counts as closed.
- When the registries disagree, **an explicit "closed" in either one wins**. Otherwise the most recently updated registry wins. Reason: CTIS often looks "recruiting" only because no recruitment end date was entered, while ClinicalTrials.gov says "Active, not recruiting". These trials are flagged `status_conflict`, and the UI says to check the official page.
- CTIS ages come from bands (0–17, 18–64, 65+), so they are marked approximate. ClinicalTrials.gov ages are exact and preferred when a trial is in both.

**Refresh:** the download script is re-runnable. Later we can fetch only records updated since the last run.

## 3. Search pipeline

```
patient description (el/en)
  → parse: Qwen (fields + English translation) | fallback: Opus-MT + regex
  → user reviews / edits the filter form + English text
  → hard filters (structured fields)
  → BM25 (free text)  ∪  dense vectors (meaning)
  → Reciprocal Rank Fusion → top K candidates → show N
  → each result: why it matched, ⚠ possible exclusions, status tag, Greek sites
```

### 3.1 Hard filters (UI inputs)
Exact checks on structured fields: age vs min/max age, sex, status tag, city/region of a Greek site, phase, healthy volunteers. They run before ranking.

### 3.2 BM25 keyword search
Searches the free text (title, conditions, summary, inclusion criteria; Greek translations where they exist). It catches exact terms that embeddings blur: drug names, mutations (`EGFR`, `BRCA2`), `HER2+`. Accents are stripped (καρκίνος → καρκινος).

### 3.3 Dense vectors
**Embedded text = title + conditions + summary + inclusion criteria. Exclusion criteria are NOT embedded.**

> **Why exclusions are not embedded:** embeddings capture what a text is *about*, not whether it says yes or no. "Exclusion: patients with diabetes" sits close to "diabetes" in vector space. So a diabetic patient's query would rank trials that **reject** diabetics *higher*, because they mention diabetes more. Cosine similarity loses negation.

Exclusion criteria are stored separately and used only for **warnings**: if a patient term appears in a trial's exclusion list, the result shows `⚠ possible exclusion: <term>`. It's a warning, not a filter, because simple text matching cannot handle phrases like "uncontrolled diabetes".

**Model:** MedCPT (NCBI, trained on PubMed search logs, separate query and document encoders) is the default. `multilingual-e5` stays available as a config option. The eval (§6) decides.

### 3.4 Fusion
Reciprocal Rank Fusion: `score(d) = Σ 1 / (k + rank_i(d))` over the BM25 and vector rankings (k = 60). It uses rank positions only, so the two kinds of score never need to be balanced against each other. UI controls: **K** = candidates retrieved per method, **N** = results shown.

## 4. Language

- **Greek query → English translation → MedCPT + BM25.** Most trial text is English-only, so translating the query makes *both* halves of the hybrid search work. (Multilingual embeddings alone would leave BM25 unable to match Greek words against English text.)
- The translation is shown to the user and can be edited before searching.
- **UI language toggle (Greek/English)** with i18n JSON files: `web/locales/el.json`, `web/locales/en.json`, elements tagged `data-i18n="key"`, choice saved in localStorage.
- **UI language and trial language are separate:** trial text is shown in Greek when CTIS has a translation, otherwise in English with an "available in English only" badge.

## 5. Parsing model (optional)

Qwen3.5 via Ollama locally (later WebLLM / transformers.js in the browser), with thinking off and temperature 0.

- **Pydantic `PatientProfile`** is the single source of truth. Its JSON schema is exported to `schema.json` and used by both Ollama's `format=` (forces valid JSON) and the browser (validated with a JS validator).
- Every field defaults to `None` / empty. The prompt says to leave out anything the user didn't state.
- **Valid ≠ correct:** the extracted fields only pre-fill the form, and the user confirms them.

| Tier | Approx. download / RAM | Role |
|---|---|---|
| Best — 9B | ~6 GB / 16 GB | Optional upgrade: medical terms, long clinical notes |
| **Standard — 4B** | ~2.5 GB / 8 GB | **Default** |
| Light — 2B | ~1.5 GB / 4 GB | Phones, older laptops |
| 0.8B | — | Offered only if the eval shows it beats the no-LLM fallback |
| None | 0 | Opus-MT + regex; user fills in the form |

The sizes above are estimates, to be replaced with measured values. A **model picker** suggests a tier for the device, shows requirements and a short "what's better" note (with eval results in plain words if they read clearly), warns before large downloads on mobile data, and has a "remove downloaded model" button.

## 6. Evaluation

**Dataset:** TREC Clinical Trials 2021 + 2022 (125 English patient descriptions with expert-judged trials). The descriptions are machine-translated to Greek, then corrected by a native speaker. Corpus = judged trials + random unjudged ones.

| Run | Purpose |
|---|---|
| A. Original English → MedCPT + BM25 | Upper bound (perfect translation) |
| B. Greek → Qwen translation → search (per model size) | Main pipeline |
| C. Greek → Opus-MT → search | No-LLM fallback |
| D. Greek → multilingual-e5, no translation | Alternative we rejected |

Metrics: nDCG@10 and Recall@100 (main measure: the gap between A and B), chrF, medical term preservation, and field extraction accuracy. Plus a hand-written set of ~30 Greek queries against the real Greek corpus.

## 7. UI

FastAPI (`localhost`) + plain HTML/JS (no framework), so the frontend can be reused on GitHub Pages.

**Patient / clinician toggle:** the API returns full data and the frontend decides what to show.

| | Patient | Clinician |
|---|---|---|
| Input | Age, sex, condition, city | + biomarkers, stage, ECOG, prior lines of therapy |
| Summary | Plain language, phase explained | Phase, design, arms/interventions, sponsor |
| Eligibility | Simple "you may / may not qualify if" | Full lists, matched terms highlighted |
| Why it matched | "Matches: breast cancer, Athens" | BM25 rank, vector rank, RRF score |

**Trial detail view:** title, status, phase, last-updated date, Greek sites, contacts, mode-specific details. It always has links to the original registry: ClinicalTrials.gov and/or EU CTIS, both when the trial is in both. A notice says to check the official registry and talk to a doctor. Detail data loads from our local copy, so the registry never learns which trial a user looks at until they click through.

**Shareable link:** `#trial=<id>` in the URL. The patient description is **never** put in the URL.

## 8. Privacy rules

- No analytics or tracking.
- The patient description is processed only on the device (localhost or in-browser).
- Model files come from pinned sources. Downloading a model never sends user text.
- The description is never put in URLs, logs or the browser history.

## 9. Repository layout

```
ingest/    fetch_ctgov.py, fetch_ctis.py, merge.py   → data/trials.db
index/     build.py → data/index/ (portable: vectors.bin, ids.json, bm25, metadata.json)
core/      schema.py, parse.py, embed.py, search.py
api/       FastAPI: /parse, /search, /trial/{id}
web/       index.html, app.js, styles.css, locales/{el,en}.json
evals/     TREC topics + Greek translations, run_eval.py, reports
```

The index is saved as portable static files from the start, so a JS version of the search can read the same files on GitHub Pages.

## 10. Build order

1. **Data download:** both sources → merged SQLite with status tags
2. **Index + search core**, tested from the command line
3. **Eval harness:** runs A–D
4. **Parsing:** Qwen + Pydantic + fallback, measured per model size
5. **FastAPI + HTML UI** with both toggles, detail view and model picker
6. **GitHub Pages:** JS search over the same index files, in-browser models
