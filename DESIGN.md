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

**Model:** MedCPT (NCBI, trained on PubMed search logs, separate query and document encoders). `multilingual-e5` was evaluated as an alternative and dropped (§6, run D).

### 3.4 Fusion
Reciprocal Rank Fusion: `score(d) = Σ 1 / (k + rank_i(d))` over the BM25 and vector rankings (k = 60). It uses rank positions only, so the two kinds of score never need to be balanced against each other. UI controls: **K** = candidates retrieved per method, **N** = results shown.

## 4. Language

- **Greek query → English translation → MedCPT + BM25.** Most trial text is English-only, so translating the query makes *both* halves of the hybrid search work. (Multilingual embeddings alone would leave BM25 unable to match Greek words against English text.)
- **Curated Greek medical glossary** (`core/glossary_el.md`, 147 abbreviations, every row reviewed by a native speaker): Greek clinical text mixes demotic terms, English loanwords and local abbreviations (`ΜΜΚΠ`, `ΧΜΘ`, `ΣΔ2`, `Ca μαστού`) that Opus-MT leaves as letters and Qwen sometimes expands wrongly. Matching is whole-word, case-sensitive and longest-first (`ΥΔ-ΠΣ` before `ΥΔ`), and Latin letters typed in place of Greek ones (`AY`) are recognised. Two rules: **ambiguous** abbreviations (`ΚΑ` = heart failure or family history) list every reading, and **before number** picks a reading by what follows (`Ca 9.2` = calcium, `Ca μαστού` = cancer). In the no-LLM mode resolved abbreviations are written out in Greek before Opus-MT and ambiguous ones are left as they are; in the LLM mode every match, ambiguous ones included, is given to Qwen as a hint.
- The translation is shown to the user and can be edited before searching.
- **UI language toggle (Greek/English)** with i18n JSON files: `web/locales/el.json`, `web/locales/en.json`, elements tagged `data-i18n="key"`, choice saved in localStorage.
- **UI language and trial language are separate (clear provenance):** trial text is shown in Greek when CTIS provides an **official** Greek translation, otherwise in English with an "available in English only" badge. Any machine-translated or plain-language simplified text is explicitly labeled as machine-translated/AI-assisted and must always be checked against the official registry; verbatim official eligibility criteria are never silently rewritten by an LLM and are always one click away.

## 5. Parsing model (optional)

One description in, one `PatientProfile` out (`core/parse.py`). Qwen3.5 4B via Ollama locally (later WebLLM / transformers.js in the browser), with thinking off, temperature 0 and a fixed seed.

- **Pydantic `PatientProfile`** (`core/schema.py`) is the single source of truth: `text_en`, `age`, `sex`, `region`, `conditions`, `biomarkers`, `stage`, `ecog`, `prior_treatments`, `prior_lines`, `negated`. `python -m core.schema` exports it to `core/schema.json` for the browser. Every field defaults to empty, and the prompt says to leave out anything the text doesn't state.
- **One Qwen call** returns the English translation and every field as one JSON object. The glossary entries found in the text are added to the prompt as hints, plus "Α = άνδρας (man)" when the text starts with the Α/Γ + age shorthand.
- **No forced JSON on Apple silicon.** Ollama's MLX runner (which runs `qwen3.5:4b` there) answers HTTP 501 "structured output is unavailable" to `format=<schema>`. The client then resends without `format`; the prompt lists the exact keys and types, the reply is validated with Pydantic, and an invalid reply gets one retry that shows the model its error. If that also fails, or Ollama isn't running, the parser falls back to the no-LLM mode and says so. Where the runner supports `format=`, the schema is still sent. Measured: 1 retry and 0 fallbacks over the 156 labelled descriptions (§6).
- **Age, sex and region come from the original text, never from the model's output.** A regex reads age and sex (Α/Γ + age, "Άνδρας 75 ετών", relatives such as "η μητέρα μου" or "ο σύζυγός μου", ages without a unit such as "τώρα είμαι 34"). Region is read from the city dictionary **only after a "lives in" cue** ("μένω / ζω / κατοικώ στη…", "we live in …"), because many city names are ordinary words (Δράμα, Πύργος). Qwen fills age or sex only where the regex finds nothing, and only when stated: a version of the prompt that let it read sex from Greek grammatical gender made it guess sex for 2 of 15 patient descriptions with no cue at all, and a wrong sex filter hides trials. Region is never asked of the model.
- **Stage:** Qwen 4B files classes such as "NYHA III" under biomarkers even when told not to, so after the call any item that is only a stage or class (NYHA, WHO, Child-Pugh, FIGO, Hoehn-Yahr, "stage / class / grade X") is moved to `stage`.
- **Positive vs. negated findings:** `negated` holds findings stated as absent ("no brain metastases" → "brain metastases"), so they are not sent as positive search terms (§3.3). Biomarker results such as HER2-negative are not negated findings. In the LLM mode the list comes from Qwen; in the no-LLM mode from the rule-based detector on Opus-MT's translation. Qwen's list is more accurate (§6); adding the rule detector's findings to it lowers precision without a recall gain worth having.
- **Search inputs:** the query list is the translation, each of its sentences, and each condition and biomarker ("both" in §6), with negated findings removed by the rule detector. Age, sex and region become filters.
- **English input** keeps the user's own words as `text_en`.
- **Valid ≠ correct:** the extracted fields only pre-fill the form, and the user confirms them.

Two modes, nothing else:

| Mode | Download / loaded RAM | Translation | Fields |
|---|---|---|---|
| **LLM: Qwen3.5 4B** (`qwen3.5:4b`) | 4.0 GB / 4.1 GB | Qwen (with glossary hints) | Extracted by Qwen, confirmed by the user; ~15 s per description |
| **No LLM** | Opus-MT 0.6 GB (float32 weights) | Glossary expansion + Opus-MT (`opus-mt-tc-big-el-en`) | Age, sex, region by regex; negated findings by the rule detector; the user fills in the rest |

Sizes are measured: Ollama download / loaded size with a 4,096-token context, on Apple silicon (MLX runner). **2B, 9B and 0.8B are dropped** (§6): 2B translates no better than Opus-MT, so on devices that can't run 4B the no-LLM mode is as good and smaller; 9B finds the same trials as 4B, 1.6× slower and with 1.9× the RAM; 0.8B would be weaker than 2B. An **LLM toggle** shows the download size and a short "what's better" note, warns before large downloads on mobile data, and has a "remove downloaded model" button.

## 6. Evaluation

**Dataset:** TREC Clinical Trials 2021 + 2022: 125 English patient descriptions (topics) with expert judgments (2 = eligible, 1 = excluded, 0 = not relevant).
- **Corpus:** every judged trial of both years, re-fetched from the ClinicalTrials.gov API and normalized with our own ingest code (48,710 trials; 15 are no longer available). The judgments were made on an April 2021 snapshot, so a few trials have changed since. That affects every run equally, so comparisons between runs stay fair, but absolute scores aren't directly comparable with published TREC results. No random unjudged trials are added: the judged set is already ~8× our Greek corpus and made of hard distractors (they were pooled from participants' top results).
- **Greek topics:** all 125 are in `evals/topics_el.md`, English original above each Greek version. The drafts were written by Claude, a model we don't evaluate, so no run gets an unfair advantage from translating its own output. A native speaker reviews each one and marks it `reviewed: yes`. Greek runs use only reviewed topics unless `--include-drafts` is passed.

| Run | Purpose |
|---|---|
| A. Original English → MedCPT + BM25 | Upper bound (perfect translation) |
| B. Greek → Qwen translation → search (per model size) | Main pipeline |
| C. Greek → Opus-MT → search | No-LLM fallback |
| D. Greek → multilingual-e5, no translation | Rejected after measuring (below); its code was removed |
| A-el. Greek searched as-is | Shows what happens without translation |

- **Opus-MT:** `Helsinki-NLP/opus-mt-tc-big-el-en` (CC-BY-4.0, pinned revision; there is no `opus-mt-el-en`). It translates sentence by sentence, with long lists split at commas, because Marian models drop the end of long inputs. transformers 5 loads this checkpoint's output layer wrongly and produces gibberish, so the code re-ties it to the embeddings.
- Run A also has variants: BM25 only, vectors only, float32, no-LLM negation, age/sex filters (taken from the description with a regex) and multi-query.

Additional comparisons on the same queries:
- **Vector precision:** int8 vs float32. Int8 is used everywhere if the loss is negligible; otherwise the local version keeps float16. **Settled: int8.** On the 125 TREC topics, float32 vs int8 differ by −0.002 nDCG@10 (95% interval −0.007 to +0.002). Build with `--keep-float` to write the float32 vectors for this comparison.
- **Negation:** LLM vs no-LLM detector. Measured as precision/recall of negated findings on the hand-written Greek set, and by the effect on retrieval. **Settled (step 4): Qwen's list in the LLM mode**, the rule detector in the no-LLM mode; removing negated findings from the queries has no measurable effect on retrieval either way, so it is kept for the exclusion notices.
- **Query strategy:** full description only vs multi-query (description + key terms). **Settled (step 4): translation + each sentence + each condition and biomarker.**

**English results (2026-11-27, `evals/reports/2026-11-27-english*.md`):** run A scores nDCG@10 0.453, P@10 0.290, Recall@100 0.267. Differences from A, with 95% intervals:
- **Hybrid vs BM25 alone:** same nDCG@10, but BM25 alone loses 0.025 Recall@100 (real). MedCPT vectors alone are much worse (−0.128 nDCG@10): long descriptions are far from the short queries MedCPT was trained on. Hybrid stays.
- **int8:** no measurable loss (above).
- **No-LLM negation:** no effect either way on TREC (−0.002 nDCG@10, interval −0.022 to +0.016). It is kept for the exclusion notices; its retrieval effect is re-measured on the Greek set.
- **Age/sex filters:** +0.038 nDCG@10, +0.056 Recall@100 (real). Extracting age and sex reliably matters (step 4).
- **Multi-query (description + each sentence):** +0.059 Recall@100 (real), nDCG@10 not significant.
- **Filters + multi-query together:** +0.045 nDCG@10, **+0.101 Recall@100** (0.368). This is the best configuration so far; the Greek runs were done both with and without it.

**Greek results (2026-11-27, all 125 topics reviewed by a native speaker, `evals/reports/2026-11-27-greek*.md`):**

| Run | Plain nDCG@10 / Recall@100 | + filters + multi-query | Gap from English (+filters+multi) |
|---|---|---|---|
| A. English original | 0.453 / 0.267 | 0.498 / 0.368 | — |
| B. Greek → Qwen3.5 4B | 0.424 / 0.265 | 0.480 / 0.360 | −0.018 nDCG (−0.042 to +0.008, not significant), −0.008 recall (n.s.) |
| C. Greek → Opus-MT | 0.404 / 0.248 | 0.455 / 0.339 | −0.043 nDCG, −0.029 recall (both real) |
| A-el. Greek untranslated | 0.114 / 0.092 | 0.005 / 0.048 | unusable |

- **Translation works.** With Qwen 4B, Greek search is within noise of searching the English original. Qwen beats Opus-MT by +0.026 nDCG@10 (interval +0.001 to +0.054) and +0.022 Recall@100 (+0.009 to +0.035). Translation quality: chrF 65.7 vs 63.0; key terms kept 62% vs 56%.
- **Opus-MT is a usable fallback** (−0.043 nDCG), but it makes meaning errors: "όγκος προστάτη" → "prostate tumor", "ατελούς κένωσης" → "incomplete bowel movement", "τρόμος" → "fright", ΑΕΕ → "GNI". These are the glossary's targets in step 4.
- **Qwen 4B's errors are rarer but clinically serious** (CABG → "aortic valve replacement", "patent arteries" → "severe disease"). Translations are shown to the user and the registry text stays the reference (§7).
- **Untranslated Greek fails** (0.114), and multi-query makes it worse (0.005): every Greek sentence adds a noise ranking to the fusion. Multi-query must only run on English (translated) text.
- **Age/sex filters work from Greek** (the regex reads "45 ετών", Άνδρας/Γυναίκα): 124 of 125 topics match the English, and the one difference is a correction in the Greek.
- **Age and sex are read from the original Greek, never from the translation.** On clinician shorthand, Qwen 4B turned "Α 55 ετών" (Α = άνδρας) into "F 55 years old" / "female". The regex also reads Α/Γ + age and relatives ("η μητέρα μου", "ο πατέρας μου"). Ages without a unit ("τώρα είμαι 34") aren't detected; the filter then stays off.

**Model size (Qwen3.5 2B / 4B / 9B, same 125 topics, `evals/reports/2026-11-27-greek-qwen-*.md`):**

| Translator | chrF | Key terms kept | nDCG@10 / Recall@100 (+filters+multi) | vs 4B: Δ nDCG@10 | vs 4B: Δ Recall@100 | Time per description* |
|---|---|---|---|---|---|---|
| Qwen 2B | 62.6 | 54% | 0.449 / 0.348 | −0.031 (−0.053 to −0.009) | −0.012 (−0.023 to −0.001) | 13.8 s |
| **Qwen 4B** | 65.7 | 62% | **0.480 / 0.360** | — | — | 21.3 s |
| Qwen 9B | 67.8 | 64% | 0.476 / 0.369 | −0.004 (−0.019 to +0.012) | +0.009 (−0.000 to +0.019) | 33.2 s |
| Opus-MT | 63.0 | 56% | 0.455 / 0.339 | −0.025 (−0.051 to +0.002) | −0.021 (−0.034 to −0.009) | — |

\*Mean over 7 TREC descriptions (~170 words), warm model, 16 GB M-series Mac, Ollama running alone.
- **4B is the only LLM kept** (2B and 9B were removed after this run; their reports stay in `evals/reports/`). 9B translates a little better (chrF +2.1) but finds the same trials, 1.6× slower and with 1.9× the RAM. 2B is no better than Opus-MT and worse than 4B on both measures, so on devices that can't run 4B, Opus-MT (no LLM) is as good and much smaller. 2B and 9B are dropped.

**Run D (multilingual-e5-base, Greek searched without translation, vectors only, `evals/reports/2026-11-27-e5.md`):** nDCG@10 0.087, Recall@100 0.041. For reference, English with MedCPT vectors only scores 0.325 / 0.228 and English with e5 vectors 0.370 / 0.197. A multilingual embedding doesn't bridge Greek patient text to English trials. Translation stays. e5 is dropped and its eval code removed; the report keeps the numbers.

**Hand-written Greek queries (31, real Greek index, open trials, graded by a native speaker; `evals/reports/2026-11-27-greek-queries.md`):** all runs use filters + multi-query except untranslated Greek. "English intent" is the one-line English summary of each query, the upper bound.

| Run | All 31: nDCG@10 / P@10 | Patient (15) | Clinician (16) |
|---|---|---|---|
| English intent | 0.777 / 0.429 | 0.814 | 0.742 |
| **Qwen 4B** | **0.707 / 0.419** | 0.740 | 0.677 |
| Opus-MT | 0.658 / 0.384 | 0.708 | 0.611 |
| Greek untranslated | 0.264 / 0.168 | 0.153 | 0.367 |

- Qwen 4B vs English intent: −0.070 nDCG@10 (−0.146 to +0.006, not significant). Opus-MT vs English intent: −0.119 (−0.208 to −0.035, real). Qwen 4B vs Opus-MT: +0.049 (−0.023 to +0.124); same direction as TREC but 31 queries are too few to make it significant.
- **Clinician shorthand is where the translators differ most, in both directions.** Opus-MT leaves abbreviations as letters: ΚΑ/ΚΕ/ΚΜ → "CA … KE … KM" (gq21), ΙΠΙ → "IPI" (gq24), ΥΔ-ΠΣ → "HR-PS" (gq25). Qwen expands them but sometimes wrongly: ΑΥ → "AF", ΔΛ → "HF" (gq20), ΠΑΥ → "PAU" (gq31), and Α (man) → "F". On those queries the other translator wins by 0.3–0.6 nDCG@10. The step-4 glossary pre-pass targets both.
- Recall@100 is ~1.0 for every translated run: the pool is only 10 deep, so nearly all known relevant trials come from these same runs. Only nDCG@10 and P@10 are meaningful here. About 100 of the 716 pairs were left `?` (unsure) and count as not relevant.

**Step 4: parser (2026-11-28, prompt v3, `evals/reports/2026-11-28-parse-*.md`; v1 in `2026-11-27-parse-*.md`).** `python -m evals.run_parse` parses 156 descriptions labelled by hand and reviewed by a native speaker (`evals/profiles_gold.md`: the 31 hand-written queries and the 125 Greek TREC topics) in four configurations: LLM / no LLM, each with and without the glossary. Lists are scored by word overlap (a prediction and a label match when they share at least half of their stemmed words), so synonyms count as misses ("CABG" vs "aortic-coronary bypass"); recall is a lower bound. Stages match on their number, with Roman numerals read as Arabic ("IB" = "1B").

Field accuracy, LLM mode (P / R for lists):

| | Patient (15) | Clinician (16) | TREC (125) |
|---|---|---|---|
| Age · sex | 12/12 · 6/8 | 16/16 · 16/16 | 125/125 · 125/125 |
| Conditions | 1.00 / 0.71 | 1.00 / 0.88 | 0.84 / 0.54 |
| Biomarkers | 1.00 / 0.50 | 0.93 / 0.71 | 0.65 / 0.48 |
| Prior treatments | 0.75 / 0.88 | 0.89 / 0.68 | 0.70 / 0.60 |
| Stage | 2/2 | 3/5 | 3/7 |
| Negated (F1) | 1.00 | 1.00 | 0.71 |

- **No invented values:** age and sex are never filled where the text states none, in any mode. The two sex misses are stated only implicitly ("είμαι παχύσαρκος", male by grammatical gender; ovarian cancer) and are accepted (§5). Region 4/4, ECOG 3/3, prior lines 2/2.
- **Negation, F1 (patient / clinician / TREC):** Qwen's list 1.00 / 1.00 / 0.71; rule detector on Qwen's translation — / 0.75 / 0.44; Qwen's list + rule detector 0.40 / 1.00 / 0.64; rule detector on Opus-MT's translation (no-LLM mode) — / 0.75 / 0.35. The prompt-v1 list missed shorthand ("χωρίς προηγούμενη θεραπεία", clinician recall 0.40); the v2 prompt fixed it with examples that are not in the labelled set.
- **The glossary matters for clinician shorthand:** without it, conditions fall to 0.86 / 0.62, prior treatments to 0.68 / 0.64 and negated recall to 0.80. Patient descriptions and TREC have few abbreviations and barely change.
- **The no-LLM mode** extracts only age, sex, region and negated findings; stage, ECOG and the lists stay empty for the user to fill in.
- **Reliability:** 1 retry after invalid JSON and 0 fallbacks to the no-LLM mode over 156 descriptions (the JSON is validated by the parser, not forced; §5). 15.0 s per description on average, 43 s at most (long TREC descriptions), 16 GB M-series Mac, Ollama alone.

Retrieval. Every run uses age/sex filters from the original Greek and multi-query; "sentences" = translation + each sentence (step 3), "fields" = translation + each condition and biomarker, "both" = all of them. Baseline: step 3's plain Qwen translation.

| Run | TREC nDCG@10 | TREC Recall@100 | Hand-written queries nDCG@10 |
|---|---|---|---|
| Step 3: plain Qwen translation | 0.480 | 0.360 | 0.686 |
| Step 3: Opus-MT | 0.455 | 0.339 | 0.643 |
| LLM · sentences | 0.464 | 0.354 | 0.729 |
| LLM · fields | 0.492 | 0.408 | 0.724 |
| LLM · both | 0.493 | 0.412 | 0.737 |
| **LLM · both · negation rule (shipped)** | **0.506** | **0.414** | **0.738** |
| LLM −glossary · sentences | 0.465 | 0.355 | 0.686 |
| No LLM · sentences (glossary + Opus-MT) | 0.453 | 0.340 | 0.712 |
| No LLM · sentences · negation rule | 0.466 | 0.337 | 0.708 |

- **The shipped configuration vs step 3:** TREC +0.026 nDCG@10 (−0.002 to +0.056) and **+0.054 Recall@100 (+0.039 to +0.070, real)**; hand-written queries +0.052 nDCG@10 (−0.003 to +0.110). Both nDCG@10 gains just miss significance; the recall gain is about 15% more eligible trials in the top 100.
- **The extracted fields are what helps.** The translation from the combined call is, on its own, slightly worse than step 3's translation-only prompt (TREC −0.016, −0.033 to +0.001); adding each condition and biomarker as a query more than makes up for it ("fields" +0.048 Recall@100, real).
- **Glossary in retrieval:** on the hand-written queries it lifts the no-LLM mode from 0.643 to 0.712 (above step 3's Qwen translation) and the LLM mode from 0.686 to 0.729 (means; no paired interval, the per-query scores of these runs aren't saved). No effect on TREC, which has few abbreviations.
- **Negation in queries:** removing negated findings with the rule detector changes nDCG@10 by −0.005 to +0.013 across the runs (means, too small to matter). Removing whole clauses that contain Qwen's negated findings ("negation llm") loses relevant trials on the hand-written queries (Recall@100 0.967), so the rule detector does the removal.
- **Judging coverage:** the hand-written-query pool was extended with the top 10 of the step-4 runs (`run_parse --pool`, 101 new pairs, 817 in total, graded by the native speaker). 75% of the shipped run's top 10 is judged, vs 78% for step 3; unjudged results count as not relevant. The new grades lowered step 3's score from 0.703 to 0.686 (more known relevant trials).

Metrics: nDCG@10 (graded, as in official TREC) and Recall@100 (main measure: the gap between A and B), plus P@10. P@10 and Recall@100 count eligible trials only. Every difference from the baseline has a 95% paired bootstrap interval over topics: an interval that excludes 0 is a real difference. Translation quality: chrF against the English original, and medical term preservation (the share of the 10 rarest corpus terms of the original that survive the round trip). Field extraction accuracy: per-field correct / labelled and list precision / recall on `evals/profiles_gold.md` (above). Plus a hand-written set of 31 Greek queries against the real Greek corpus (`evals/greek_queries.md`, reviewed by a native speaker): 15 **colloquial patient descriptions** and 16 in **clinician shorthand/abbreviations** (`ΜΜΚΠ`, `ΧΜΘ`, `ΣΔ2`, etc.). The top 10 open trials from 4 step-3 runs and the step-4 parser runs are pooled into `evals/greek_judgments.md` (817 pairs) and graded by the native speaker on the TREC scale; `python -m evals.greek_queries eval` then scores every translator, split by query type.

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
core/      text.py (tokenizer), embed.py, bm25.py, search.py, negation.py,
           schema.py + schema.json (PatientProfile), parse.py, demographics.py (age/sex/region regex),
           glossary.py + glossary_el.md, translate.py (Opus-MT, Ollama client)
api/       FastAPI: /parse, /search, /trial/{id}
web/       index.html, app.js, styles.css, locales/{el,en}.json
evals/     TREC topics + Greek translations, hand-written queries + grades, profiles_gold.md, run_eval.py, run_parse.py, reports
```

## 10. Build order

1. **Data download:** both sources → merged SQLite with status tags
2. **Index + search core**, tested from the command line
3. **Eval harness:** runs A–D
4. **Parsing:** Qwen 4B + Pydantic vs the no-LLM fallback (incl. LLM vs no-LLM negation). Done (§5, §6)
5. **FastAPI + HTML UI** with both toggles, detail view and LLM on/off
6. **GitHub Pages:** JS search over the same index files, in-browser models

### Static deployment reality check (Step 6)
- **Index size (to decide):** the data has 5,802 trials, 1,006 of them open. With 768-dimension MedCPT vectors and about 3 chunks per trial, the vectors are ~13 MB int8 for all trials, or ~2.3 MB for open trials only. The status shards let the site load `open` first and fetch `closed` only on demand. Measured (step 2): `open` = vectors.i8 1.7 MB, bm25.json 1.1 MB, **trials.json 8.5 MB**; `closed` = 7.7 MB / 3.8 MB / **24 MB**. The trial records, not the vectors, are the big part. For the web they should be split into a small result-card file plus per-trial detail files loaded on click.
- **In-browser models & WebGPU:** Running MedCPT's query encoder in the browser requires a quantized ONNX (`q8`) export for `transformers.js`, and Qwen 4B requires WebGPU (still uneven on mobile browsers and older laptops). The **zero-model path** (BM25 + region/age/sex filters + curated Greek glossary) must therefore work cleanly standalone on mobile.
- **Automated refresh:** a scheduled GitHub Action (e.g. weekly) should re-download, rebuild and publish the static index so `data_fetched_at` stays current. **CTIS may block cloud servers** (it returned 403 Forbidden once during development), so the refresh must tolerate a CTIS failure: keep the last good CTIS data, still refresh ClinicalTrials.gov, and show each source's own date.
