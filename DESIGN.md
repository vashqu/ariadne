# Clinical Trial Searcher — Design

A local, privacy-first tool that matches a patient description (written in Greek or English) to clinical trials running in Greece. Anyone can clone it and run it for free. A later version will run entirely in the browser on GitHub Pages.

> Not medical advice. Retrieval, translation, and parsing use AI; results are candidates that must always be verified against the official registry together with a doctor. The official registry is always the source of truth.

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
Exact checks on structured fields: age vs min/max age, sex, status tag, Greek region, phase, healthy volunteers. They run before ranking.

- **Fail-open on missing data:** registry metadata is often incomplete. If a trial has no recorded `min_age`, `max_age`, sex, or phase, hard filters keep it (and flag the field as unspecified) rather than silently dropping potentially eligible trials.
  - No `max_age` in the registry means "no upper limit", so keeping those trials is correct anyway.
  - **Phase:** observational studies have no phase because it doesn't apply, not because it's missing. When the user selects a phase, observational studies are excluded. Interventional trials with no recorded phase are kept and flagged.
- **Greek geography normalized to regions:** raw city strings are inconsistent: 569 different spellings in the data, e.g. `Chaïdári` / `Chaidari` / `Haidari`, `Pátrai` / `Patras`, `Heraklion, Crete`, and mixed Greek/Latin letters like `Νikaia`. Patients also often travel within a region. Each Greek site is mapped to one of the 13 administrative regions (Attica, Central Macedonia, Crete, …):
  1. **Postcode first:** Greek postcode prefixes map to regions (e.g. 10–19 → Attica, 54–57 → Thessaloniki / Central Macedonia).
  2. **Then a normalized city dictionary:** accents stripped, Greek look-alike letters fixed, suffixes like ", Crete" removed.
  3. **Unmatched → `unknown`, fail-open:** a trial with a site of unknown region is kept under a region filter and flagged.

### 3.2 BM25 keyword search
Searches the free text (title, conditions, summary, inclusion criteria; Greek translations where they exist). It catches exact terms that embeddings blur: drug names, mutations (`EGFR`, `BRCA2`), `HER2+`. Accents are stripped (καρκίνος → καρκινος).

- **Never indexed:** exclusion criteria, and eligibility text that couldn't be split. Keyword matching has the same negation problem as embeddings.
- **Receptor and biomarker status stay single terms:** `HER2-negative`, `HER2 (-)`, `HER2-` → `her2neg`; `EGFR-mutant`, `EGFR+` → `egfrpos`. Otherwise `HER2-negative` would split into `her2` + `negative`, and `her2` would match HER2-positive trials. A bare `HER2` with no status stays `her2`.
- **Tokenizer:** lowercase, accents stripped, Snowball stemming for English and Greek, small stopword lists. Title and conditions count double (a light field boost). The rules are kept simple so the JS version can reproduce them exactly.
- **IDF is computed across all loaded shards,** so scores are comparable when searching open and closed trials together.

### 3.3 Dense vectors
**Embedded text = title + conditions + summary + inclusion criteria. Exclusion criteria are NOT embedded.**

- **Chunking for MedCPT's 512-token limit:** MedCPT's encoder truncates at 512 tokens, which would routinely cut off long oncology inclusion criteria. Each trial is therefore field-split and chunked—embedding `title + conditions + summary` separately from chunked inclusion criteria—and scored using max-similarity across its chunks.
- **Patient-side negation:** negation in the patient description (e.g. *"no brain metastases"*, *"HER2-negative"*, *"no prior immunotherapy"*) causes the same problem in reverse—BM25 and embeddings would match `"brain metastases"` to trials *requiring* them. Positive findings are separated from negated/absent findings in `PatientProfile` (§5); negated phrases are stripped from the positive retrieval query, and standard shorthand (`HER2-` → `HER2-negative`) is normalized.
  - **Two implementations, both benchmarked (§6):** the LLM version (Qwen fills the negated fields) and a **no-LLM version**, a rule-based detector in the style of NegEx. It uses English and Greek trigger words (*no, without, denies, negative for, χωρίς, όχι, δεν έχει, αρνητικό, απουσία*) with a limited scope that ends at punctuation or words like "but" / "αλλά".
  - **Pseudo-triggers are not negation:** *"not responding to methotrexate"* means methotrexate-refractory, a positive fact, and stays in the query. The same goes for *not well controlled*, *no response*, *δεν ανταποκρίνεται*, … . Biomarker statuses (*HER2-negative*, *αρνητικό για HIV*) are facts, not negations, either.
  - **Negated findings also suppress exclusion warnings:** "no diabetes" never triggers a diabetes warning. When a negated finding appears in a trial's *inclusion* criteria, the result gets a neutral notice ("Negated finding mentioned in inclusion criteria — verify").
- **Multi-query search:** the search takes a list of queries, e.g. the full description plus each key condition. Every query produces a BM25 ranking and a vector ranking, and all of them are fused together with RRF. This follows TrialGPT's approach of retrieving with key terms. It also suits MedCPT's query encoder, which was trained on short queries.

> **Why exclusions are not embedded:** embeddings capture what a text is *about*, not whether it says yes or no. "Exclusion: patients with diabetes" sits close to "diabetes" in vector space. So a diabetic patient's query would rank trials that **reject** diabetics *higher*, because they mention diabetes more. Cosine similarity loses negation.

Exclusion criteria are stored separately and used only for **non-blocking warnings**: if a patient term appears in a trial's exclusion list, the result shows a neutral notice (`⚠ Term mentioned in exclusion criteria: <term> — verify with trial text`). It is never a hard filter, because simple text matching has known blind spots: it misses synonyms and lab proxies (*"metformin"* → *"diabetes mellitus"*, *"renal failure"* → *"eGFR < 30"*) and can false-alarm on qualified exclusions (*"uncontrolled hypertension"*). A lightweight synonym map for common comorbidities and lab values can be added later to improve coverage without needing an LLM.

**Model:** MedCPT (NCBI, trained on PubMed search logs, separate query and document encoders) is the default. `multilingual-e5` stays available as a config option. The eval (§6) decides.

### 3.4 Fusion
Reciprocal Rank Fusion: `score(d) = Σ 1 / (k + rank_i(d))` over the BM25 and vector rankings (k = 60). It uses rank positions only, so the two kinds of score never need to be balanced against each other. UI controls: **K** = candidates retrieved per method, **N** = results shown.

## 4. Language

- **Greek query → English translation → MedCPT + BM25.** Most trial text is English-only, so translating the query makes *both* halves of the hybrid search work. (Multilingual embeddings alone would leave BM25 unable to match Greek words against English text.)
- **Curated Greek medical glossary (no-LLM fallback):** Greek clinical text mixes demotic terms, English loanwords, and local medical abbreviations (`ΜΜΚΠ`, `ΧΜΘ`, `ΑΚΘ`, `ΔΜ2`, `Ca μαστού`) that generic Opus-MT handles poorly. A small curated Greek→English medical glossary/abbreviation pre-pass runs before Opus-MT in the no-LLM path.
- The translation is shown to the user and can be edited before searching.
- **UI language toggle (Greek/English)** with i18n JSON files: `web/locales/el.json`, `web/locales/en.json`, elements tagged `data-i18n="key"`, choice saved in localStorage.
- **UI language and trial language are separate (clear provenance):** trial text is shown in Greek when CTIS provides an **official** Greek translation, otherwise in English with an "available in English only" badge. Any machine-translated or plain-language simplified text is explicitly labeled as machine-translated/AI-assisted and must always be checked against the official registry; verbatim official eligibility criteria are never silently rewritten by an LLM and are always one click away.

## 5. Parsing model (optional)

Qwen3.5 via Ollama locally (later WebLLM / transformers.js in the browser), with thinking off and temperature 0.

- **Pydantic `PatientProfile`** is the single source of truth. Its JSON schema is exported to `schema.json` and used by both Ollama's `format=` (forces valid JSON) and the browser (validated with a JS validator).
- Every field defaults to `None` / empty. The prompt says to leave out anything the user didn't state.
- **Positive vs. negated findings:** `PatientProfile` separates positive conditions/biomarkers from negated or absent findings (e.g. `HER2-`, no brain metastases, no prior immunotherapy) so negated terms are not sent as positive search terms (§3.3).
- **Valid ≠ correct:** the extracted fields only pre-fill the form, and the user confirms them.

| Tier | Approx. download / RAM | Role |
|---|---|---|
| Best — 9B | ~6 GB / 16 GB | Optional upgrade: medical terms, long clinical notes |
| **Standard — 4B** | 4.0 GB (measured, Ollama `qwen3.5:4b`) / 8 GB | **Default** |
| Light — 2B | ~1.5 GB / 4 GB | Phones, older laptops |
| 0.8B | — | Offered only if the eval shows it beats the no-LLM fallback |
| None | 0 | Opus-MT + regex; user fills in the form |

The sizes above are estimates, to be replaced with measured values. A **model picker** suggests a tier for the device, shows requirements and a short "what's better" note (with eval results in plain words if they read clearly), warns before large downloads on mobile data, and has a "remove downloaded model" button.

## 6. Evaluation

**Dataset:** TREC Clinical Trials 2021 + 2022: 125 English patient descriptions (topics) with expert judgments (2 = eligible, 1 = excluded, 0 = not relevant).
- **Corpus:** every judged trial of both years, re-fetched from the ClinicalTrials.gov API and normalized with our own ingest code (48,710 trials; 15 are no longer available). The judgments were made on an April 2021 snapshot, so a few trials have changed since. That affects every run equally, so comparisons between runs stay fair, but absolute scores aren't directly comparable with published TREC results. No random unjudged trials are added: the judged set is already ~8× our Greek corpus and made of hard distractors (they were pooled from participants' top results).
- **Greek topics:** all 125 are in `evals/topics_el.md`, English original above each Greek version. The drafts were written by Claude, a model we don't evaluate, so no run gets an unfair advantage from translating its own output. A native speaker reviews each one and marks it `reviewed: yes`. Greek runs use only reviewed topics unless `--include-drafts` is passed.

| Run | Purpose |
|---|---|
| A. Original English → MedCPT + BM25 | Upper bound (perfect translation) |
| B. Greek → Qwen translation → search (per model size) | Main pipeline |
| C. Greek → Opus-MT → search | No-LLM fallback |
| D. Greek → multilingual-e5, no translation | Alternative we rejected (needs a second ~100k-chunk embedding; run last) |
| A-el. Greek searched as-is | Shows what happens without translation |

- **Opus-MT:** `Helsinki-NLP/opus-mt-tc-big-el-en` (CC-BY-4.0, pinned revision; there is no `opus-mt-el-en`). It translates sentence by sentence, with long lists split at commas, because Marian models drop the end of long inputs. transformers 5 loads this checkpoint's output layer wrongly and produces gibberish, so the code re-ties it to the embeddings.
- Run A also has variants: BM25 only, vectors only, float32, no-LLM negation, age/sex filters (taken from the description with a regex) and multi-query.

Additional comparisons on the same queries:
- **Vector precision:** int8 vs float32. Int8 is used everywhere if the loss is negligible; otherwise the local version keeps float16. (First sanity check on 8 queries, vector search only: 19–20 of the top 20 identical, but #1 swapped between near-tied trials in 3 of 8. Needs the judged eval to settle.) Build with `--keep-float` to write the float32 vectors for this comparison.
- **Negation:** LLM vs no-LLM detector. Measured as precision/recall of negated findings on the hand-written Greek set, and by the effect on retrieval.
- **Query strategy:** full description only vs multi-query (description + key terms).

Metrics: nDCG@10 (graded, as in official TREC) and Recall@100 (main measure: the gap between A and B), plus P@10. P@10 and Recall@100 count eligible trials only. Every difference from the baseline has a 95% paired bootstrap interval over topics: an interval that excludes 0 is a real difference. Translation quality: chrF against the English original, and medical term preservation (the share of the 10 rarest corpus terms of the original that survive the round trip). Field extraction accuracy comes in step 4. Plus a hand-written set of ~30 Greek queries against the real Greek corpus, split between **colloquial patient descriptions** and **clinician shorthand/abbreviations** (`ΜΜΚΠ`, `ΧΜΘ`, `ΔΜ2`, etc.).

## 7. UI

FastAPI (`localhost`) + plain HTML/JS (no framework), so the frontend can be reused on GitHub Pages.

**Patient / clinician toggle:** the API returns full data and the frontend decides what to show.

| | Patient | Clinician |
|---|---|---|
| Input | Age, sex, condition, region | + biomarkers, stage, ECOG, prior lines of therapy |
| Summary | Plain-language overview (labeled), phase explained | Phase, design, arms/interventions, sponsor |
| Eligibility | Key trial requirements (from registry); verbatim criteria always accessible | Full lists, matched terms highlighted |
| Why it matched | "Matches: breast cancer, Attica" | BM25 rank, vector rank, RRF score |

**Regulatory boundary (EU MDR / MDCG 2019-11) & AI transparency:** this is strictly an information retrieval tool over public registries, not clinical decision support or eligibility determination. The UI never displays an eligibility verdict (avoiding phrasing like *"you qualify / may not qualify"*); it shows neutral labels (*"Key trial requirements (from registry)"*, *"Term mentioned in exclusion criteria — verify with trial text"*). It explicitly states that retrieval, parsing, and any machine translation use AI and must always be verified by the user together with a doctor against the official registry.

**Data freshness:** `manifest.json` stores `data_fetched_at`, the time each registry was last downloaded, plus `built_at` for the index build. The UI shows `Data last updated: YYYY-MM-DD` from **`data_fetched_at`** (the oldest of the two sources), not from `built_at`: rebuilding the index from old data must not make the data look fresh. A staleness warning appears when the data is more than 30 days old.

**Trial detail view:** title, status, phase, last-updated date, Greek sites, contacts, mode-specific details. It always has links to the original registry: ClinicalTrials.gov and/or EU CTIS, both when the trial is in both. Verbatim official registry text is always accessible alongside any plain-language or machine-translated view. A notice says retrieval is AI-assisted and to verify against the official registry with a doctor. Detail data loads from our local copy, so the registry never learns which trial a user looks at until they click through.

**Shareable link:** `#trial=<id>` in the URL. The patient description is **never** put in the URL.

## 8. Privacy rules

- No analytics or tracking.
- The patient description is processed only on the device (localhost or in-browser).
- Model files come from pinned sources. Downloading a model never sends user text.
- The description is never put in URLs, logs or the browser history.

## 9. Storage and repository layout

**SQLite is the source of truth. The search index is plain files.**
- `data/trials.db` (SQLite) holds the raw registry JSON and the merged trials. Every search result traces back to its raw registry record, which keeps results auditable.
- `data/index/` holds int8 vectors, compact BM25 JSON and trial JSON, **sharded by status** (`open` / `closed`). The local app and the GitHub Pages version read the same files with the same logic. The default search (open trials) only loads the small `open` shard.
- No vector database: brute-force search over ~17k vectors takes about 1 ms, and the browser can't run Chroma or SQLite FTS5 anyway.

```
data/trials.db                 SQLite: raw registry JSON + merged trials (source of truth)
data/index/
  manifest.json                model, dims, quantization, shards, data_fetched_at, built_at
  open/   vectors.i8  scales.f32  chunks.json  bm25.json  trials.json
  closed/ vectors.i8  scales.f32  chunks.json  bm25.json  trials.json
```

- `vectors.i8` + `scales.f32`: one int8 vector per chunk with a per-vector scale (dot product ≈ `q · v_i8 × scale`).
- `chunks.json`: maps each vector to its trial and field (`title+summary`, `inclusion #2`, …) for best-chunk scoring.
- `trials.json`: compact trial records for results and the detail view. It's a generated copy of SQLite, because the browser can't read SQLite.

```
ingest/    fetch_ctgov.py, fetch_ctis.py, merge.py, regions.py   → data/trials.db
index/     build.py                                              → data/index/
core/      text.py (tokenizer), embed.py, bm25.py, search.py, schema.py, parse.py, negation.py
api/       FastAPI: /parse, /search, /trial/{id}
web/       index.html, app.js, styles.css, locales/{el,en}.json
evals/     TREC topics + Greek translations, run_eval.py, reports
```

## 10. Build order

1. **Data download:** both sources → merged SQLite with status tags
2. **Index + search core**, tested from the command line
3. **Eval harness:** runs A–D
4. **Parsing:** Qwen + Pydantic + fallback, measured per model size
5. **FastAPI + HTML UI** with both toggles, detail view and model picker
6. **GitHub Pages:** JS search over the same index files, in-browser models

### Static deployment reality check (Step 6)
- **Index size (to decide):** the data has 5,802 trials, 1,006 of them open. With 768-dimension MedCPT vectors and about 3 chunks per trial, the vectors are ~13 MB int8 for all trials, or ~2.3 MB for open trials only. The status shards let the site load `open` first and fetch `closed` only on demand. Measured (step 2): `open` = vectors.i8 1.7 MB, bm25.json 1.1 MB, **trials.json 8.5 MB**; `closed` = 7.7 MB / 3.8 MB / **24 MB**. The trial records, not the vectors, are the big part. For the web they should be split into a small result-card file plus per-trial detail files loaded on click.
- **In-browser models & WebGPU:** Running MedCPT's query encoder in the browser requires a quantized ONNX (`q8`) export for `transformers.js`, and Qwen 2B–4B requires WebGPU (still uneven on mobile browsers and older laptops). The **zero-model path** (BM25 + region/age/sex filters + curated Greek glossary) must therefore work cleanly standalone on mobile.
- **Automated refresh:** a scheduled GitHub Action (e.g. weekly) should re-download, rebuild and publish the static index so `data_fetched_at` stays current. **CTIS may block cloud servers** (it returned 403 Forbidden once during development), so the refresh must tolerate a CTIS failure: keep the last good CTIS data, still refresh ClinicalTrials.gov, and show each source's own date.
