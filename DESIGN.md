# ARIADNE — Design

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

**Step 6a: the browser version** (`evals/run_browser.py`, report `evals/reports/2026-11-29-browser.md`). Everything as the static site would run it: no LLM, regex age/sex/region, rule negation, queries "both". 8-bit models are the exact ONNX files the browser would load (Transformers.js 3.7.6 conversion settings), run with greedy decoding: Transformers.js accepts `num_beams` but keeps only the top token at each step.

| Run (nDCG@10) | Download | Hand-written queries | TREC Greek | TREC English |
|---|---|---|---|---|
| Reference: local no-LLM mode (Opus-MT float32, 4 beams + MedCPT float32) | — | 0.707 | 0.466 | 0.504 |
| **Search pack: Opus-MT big 8-bit + MedCPT 8-bit (chosen)** | 411 MB | **0.711** | 0.441 | 0.481 |
| Opus-MT big 8-bit only (no MedCPT) | 301 MB | 0.620 | 0.414 | — |
| Small pack: Opus-MT grk-en 8-bit + MedCPT 8-bit | 179 MB | 0.665 | 0.412 | — |
| **No model: glossary abbreviations + written-out terms (default)** | 0 | **0.499** | 0.211 | 0.484 (BM25) |
| No model: glossary abbreviations only | 0 | 0.459 | 0.197 | — |
| No model: Greek as typed | 0 | 0.378 | 0.202 | — |

- **Without a model, Greek search is about half as good** (TREC 0.21 vs 0.44; the TREC pool is deep, so this gap is reliable). The index is English, so Greek text only matches through the glossary, drug names, codes and numbers. Matching the glossary's written-out Greek terms in any grammatical form (`καρδιακής ανεπάρκειας` → heart failure) lifts the hand-written queries from 0.378 to 0.499 and Recall@100 from 0.53 to 0.84. The no-model runs' top 10 was added to the judging sheet (182 pairs) and graded: 81–85% of it is now judged (it was 38–52%), which raised its score only slightly (0.483 → 0.499).
- **The search pack matches the local app on the hand-written queries** (+0.004, −0.026 to +0.039) and is slightly lower on TREC Greek (−0.025, −0.039 to −0.011). 4 beams was not better than greedy (0.685 / 0.447), so no custom beam search is needed. MedCPT is worth its 110 MB for Greek (−0.088 without it, −0.161 to −0.025). The small translator is weaker (chrF 56 vs 63; TREC −0.054, real).
- **Official CTIS condition names for free text (no model):** CTIS trials list their conditions in Greek and English in parallel; 467 Greek → English names (core/conditions.py) matched in any grammatical form after the glossary: hand-written queries 0.515 vs 0.499 (+0.016, −0.004 to +0.044) and Recall@100 0.912 vs 0.837 (+0.075, +0.000 to +0.175); TREC no change (−0.003). Most official names are long titles ("Τριπλά αρνητικός καρκίνος του μαστού") that rarely appear in a description; the common everyday terms ("καρκίνος του μαστού") are not among them. The names are used for the fields (dropdown, Greek typed into a field); for free text: decision pending.
- **Everyday terms in the glossary (no model):** 73 common conditions and treatments as patients write them ("καρκίνος του μαστού", "χημειοθεραπεία", "σκλήρυνση κατά πλάκας"; core/glossary_el.md, own table, native-speaker review). Each was checked against all Greek text of the eval sets and the CTIS trials for unrelated matches (λέμφωμα → λεμφ* would match λεμφαδένες), fixed with explicit stems (`λεμφωμ*`) or `exact`. Measured as drafts: hand-written queries 0.528 vs 0.499 (+0.029, +0.000 to +0.067), Recall@100 0.912 vs 0.837; TREC Greek 0.232 vs 0.211 (**+0.021, +0.003 to +0.042, real**), Recall@100 +0.015 (+0.006 to +0.025). With them, the CTIS names add little more (+0.005 nDCG@10). After review (107 terms: 73 drafts plus 34 added by the reviewer, rechecked for unrelated matches): hand-written 0.548 (+0.049 over no everyday terms), Recall@100 0.972; TREC Greek 0.231 (+0.020). The hand-written gain is likely optimistic, since the reviewer also wrote those queries; TREC is the fairer number. CTIS names on top: hand-written +0.029 (+0.000 to +0.072), TREC −0.003 (−0.026 to +0.019).
- **MedCPT 8-bit vs float32:** −0.023 nDCG@10 on English TREC (real); per-channel quantization might recover it at the same size (not tried).
- **Speed, one thread** (GitHub Pages can't send the headers multi-threaded WebAssembly needs), onnxruntime-web 1.31.1: on a current Android phone (Firefox, 8 cores) reading the open-trial records takes 20 ms, BM25 0.2 ms and the vector scores 30 ms per query; MedCPT 154 ms per query (0.5 s per description), Opus-MT big 2.1 s per description (2.5 s at most), loading the pack into memory 16 s. The phone matched a 16 GB M-series Mac running the same engine.

Metrics: nDCG@10 (graded, as in official TREC) and Recall@100 (main measure: the gap between A and B), plus P@10. P@10 and Recall@100 count eligible trials only. Every difference from the baseline has a 95% paired bootstrap interval over topics: an interval that excludes 0 is a real difference. Translation quality: chrF against the English original, and medical term preservation (the share of the 10 rarest corpus terms of the original that survive the round trip). Field extraction accuracy: per-field correct / labelled and list precision / recall on `evals/profiles_gold.md` (above). Plus a hand-written set of 31 Greek queries against the real Greek corpus (`evals/greek_queries.md`, reviewed by a native speaker): 15 **colloquial patient descriptions** and 16 in **clinician shorthand/abbreviations** (`ΜΜΚΠ`, `ΧΜΘ`, `ΣΔ2`, etc.). The top 10 open trials from 4 step-3 runs, the step-4 parser runs and the step-6a no-model runs are pooled into `evals/greek_judgments.md` (999 pairs, 142 still to grade) and graded by the native speaker on the TREC scale; `python -m evals.greek_queries eval` then scores every translator, split by query type.

## 7. UI

The local app is FastAPI on `127.0.0.1` with plain HTML/JS and no framework, so step 6 can reuse the frontend on GitHub Pages. Run it with `uv run python -m api`.

**Name and logo:** ARIADNE, after Ariadne's thread through the labyrinth. The header shows **ΑΡΙΑΔΝΗ** in both languages. The logo is an inline SVG: the thread winds out of a three-ring labyrinth and becomes the first Α. It uses the page's colour tokens, so it follows light and dark mode. `web/favicon.svg` is the labyrinth alone. No external fonts or images.

**Flow: two ways in, both visible from the start.** Nothing is searched until the user has seen the fields.
1. **Describe (optional):** free text in Greek or English → `POST /api/parse`.
2. **Fill in or check:** the fields form is shown from the start, empty, so someone who doesn't want to write a description fills in the fields directly. Analyse **merges** into it: what the person set themselves (age, sex, region, list entries) is kept, and only earlier analysis results are replaced. Conditions and prior treatments have a **dropdown that narrows as you type** (accent-insensitive, every typed word must start a word of the name; most-used first, with the number of open trials): condition names from the trials, English and the official Greek CTIS names, and intervention names (type prefix and dose removed; no placebos, tests or behavioural interventions), from `GET /api/suggestions` / `data/suggestions.json` (core/conditions.py), loaded on first use. A Greek name from the dropdown is added as its official English name and both are searched. **Greek typed into any list field is converted** like the description (`POST /api/convert`: the glossary and the official CTIS names, longest match first; in the local app Opus-MT when Greek words remain); the entry shows "original → English" so a wrong conversion can be removed, and the original is searched too (it matches the official Greek texts). Each field shows a badge for where it came from: from the text (regex), AI, rule, glossary or Opus-MT. A note says when the AI was off, unavailable or gave an unusable answer, and what was used instead. Only what is shown here is searched (`POST /api/search`).
   - Patient mode: translation (editable), glossary expansions used, age, sex, region, conditions, findings stated as absent. Biomarkers and prior treatments are still searched and listed in one line.
   - Clinician mode adds biomarkers, prior treatments, stage, ECOG and prior lines. Stage, ECOG and prior lines are shown but are not filters.
   - "More filters": phase and closed trials.
3. **Results:** up to 20 cards with status, phase, ages, sex, regions, the registry summary, "Matches: …", data-quality flags and neutral notices. Clinician mode adds BM25 rank, vector rank, best field and RRF score, plus the list of queries that were run.

**Patient / clinician toggle:** the API returns full data and the frontend decides what to show.

| | Patient | Clinician |
|---|---|---|
| Review fields | Age, sex, region, conditions, absent findings | + biomarkers, prior treatments, stage, ECOG, prior lines |
| Summary | Registry summary, phase explained in plain words; optional AI summary | Registry summary; sponsor, study type, healthy volunteers |
| Eligibility | "Key trial requirements (from the registry)": first 5 inclusion and exclusion criteria, all on demand | Full lists, matched terms highlighted |
| Why it matched | "Matches: breast cancer · site in Attica" | + BM25 rank, vector rank, best field, RRF score, queries |

**Language:** the interface switches between Greek and English (`web/locales/strings.md` → `el.json` / `en.json`, every Greek row reviewed by a native speaker; an unreviewed row falls back to English). In the Greek interface, the trial text is the official Greek registry text when CTIS has it, with a toggle to the English text and a note saying which one is shown. Trials with English text only carry an "Available in English only" badge.

**AI summary (optional, both modes):** "Simplify with AI" asks Qwen (`POST /api/simplify`) for three short answers in the interface language: what is studied, who the study is looking for, what taking part involves. It is built from the English registry text only; no patient text is sent. It never says whether the reader is eligible. The box is headed, in the interface language, as AI text that may contain errors or omissions, with the registry text below as the reference. Summaries are cached by trial, last-updated date, language and prompt version. Qwen 4B's Greek has occasional grammar errors.

**AI model button:** shows on / off / not available. The dialog compares with and without AI, downloads the model with a progress bar (Ollama `/api/pull`; only the model name is sent), removes it, and links to Ollama when Ollama isn't running. Without AI the app still works: glossary + Opus-MT translation and rule-based negation.

**Regulatory boundary (EU MDR / MDCG 2019-11) & AI transparency:** this is strictly an information retrieval tool over public registries, not clinical decision support or eligibility determination. The UI never displays an eligibility verdict (avoiding phrasing like *"you qualify / may not qualify"*); it shows neutral labels (*"Key trial requirements (from registry)"*, *"Term mentioned in exclusion criteria — verify with trial text"*). A banner on every page, the footer, the review step and the detail view state that retrieval, parsing, translation and summaries use AI and must always be verified against the official registry together with a doctor.

**Data freshness:** `manifest.json` stores `data_fetched_at`, the time each registry was last downloaded, plus `built_at` for the index build. The footer shows `Data last updated: YYYY-MM-DD` from **`data_fetched_at`** (the oldest of the two sources), not from `built_at`: rebuilding the index from old data must not make the data look fresh. A staleness warning appears when the data is more than 30 days old.

**Trial detail view:** an overlay with title, status, phase, registry IDs, last-updated date, summary, conditions, interventions, ages, sex, requirements or full criteria (matched terms highlighted), notices, Greek sites grouped by region, contacts (phone and email links) and links to the original registry: ClinicalTrials.gov and/or EU CTIS, both when the trial is in both. A notice says retrieval is AI-assisted and to verify against the official registry with a doctor. Detail data loads from our local copy, so the registry never learns which trial a user looks at until they click through.

**AI Natural Language Search Option on the static site (step 6c; "the search pack" in the code and below):** the AI button becomes "AI Natural Language Search: on / off / not downloaded". Greek: «Επιλογή αναζήτησης σε φυσική γλώσσα με τεχνητή νοημοσύνη», button «Αναζήτηση σε φυσική γλώσσα με ΤΝ».
- **First visit: the choice over the page, once.** The option's dialog opens on arrival (not over a shared `#trial=` link) with the explanation and **Use for this visit**, **Save in this browser**, **Not now**. Closing it in any way, or choosing, means it is never shown on arrival again.
- **Then, never pushy:** an inline note in the review step, shown only for Greek descriptions analysed without the models. It explains the trade-off in plain words: without the models only abbreviations and some common medical terms are understood, so relevant trials can be missed; the models translate the description and understand its medical meaning on this device; nothing typed is sent anywhere; it is a 414 MB download (better on Wi-Fi) and only the model files are fetched, from Hugging Face. Same three buttons; "Not now" hides the note (remembered as a preference, like the language).
- **Use for this visit:** the files are kept in memory only, so nothing stays on the device; they are downloaded again on the next visit.
- **Save in this browser:** the files go into the browser's storage (Cache API) after the free space is checked; the site asks the browser to keep them (`navigator.storage.persist()`), otherwise the browser may clear them when space runs low. The panel then shows "Saved in this browser · 414 MB" with a **Delete** button (with confirmation) that removes the files.
- Download with a progress bar and cancel; every file's SHA-256 is checked before use.

**Shareable link:** `#trial=<id>` in the URL. The patient description is **never** put in the URL.

## 8. Privacy rules

- No analytics or tracking.
- The patient description is processed only on the device (localhost or in-browser).
- Model files come from pinned sources. Downloading a model never sends user text.
- The description is never put in URLs, logs or the browser history.
- On the static site, search and the optional models run in the browser. GitHub sees the visitor's IP address and which shard files load, never the description or which trial is opened (whole-shard bundles, `#trial=<id>` stays in the browser). Hugging Face sees the IP address and that the search pack was downloaded, never any text. The Content-Security-Policy is set in the page (Pages can't send headers).
- **Named people in the registry data (decided 2026-11-30):** CTIS publishes each site's principal investigator (name, professional phone and email; Regulation (EU) 536/2014 Art. 81 transparency, on EMA's public-interest basis, with a right to object), and ClinicalTrials.gov publishes central and site contacts. Whoever republishes them becomes a controller of that personal data, and ARIADNE doesn't need it, so **the public copies (the site and the `data` release) carry no contact details at all**. "Organisation" contacts aren't safe either: a CTIS site's organisation email is the investigator's own at 98.5% of sites (67,570 of 68,584), and sponsors' "functional" contact points are often a named doctor's personal address. The weekly Action downloads with `--no-personal-data` (`ingest/privacy.py`): it removes CTIS `personInfo` and sponsors' public and scientific contact points, ClinicalTrials.gov central, site and official contacts and the responsible investigator's name, every email/phone/fax field, and email addresses inside free text (→ "[email removed]"). It then compacts the database and refuses to save it if any remain (`python -m ingest.privacy`). The site's `trials.json` has no contacts; the detail view says the sites' contacts, including the doctors, are in the official registry, and links to it. Left on purpose: the sponsor's and the sites' names, which are part of the trial's registered identity. About 40 ClinicalTrials.gov trials name a doctor as sponsor (investigator-led), and about 33 sites are registered under a doctor's name. The local app keeps the full records on the user's machine. **Reuse terms:** the CTIS portal has no legal notice of its own (© EMA); [EMA's legal notice](https://www.ema.europa.eu/en/about-us/legal-notice) allows reproduction "for non-commercial and commercial purposes, provided that EMA is always acknowledged as the source" in each copy, except content supplied by third parties (documents; ARIADNE uses structured fields only). The footer and the `data` release credit EMA. *(2026-11-30: the first `data` release briefly held the unscrubbed database; it was removed with 0 downloads.)*
- How the local app enforces this: it listens on `127.0.0.1` only and refuses other host names (DNS rebinding); `POST`/`DELETE` must be JSON, so another site can't submit a form to it; the page has no `<form>`; a strict Content-Security-Policy allows only this server; `no-store` on API responses; `Referrer-Policy: no-referrer`; request logging is off. The browser stores only the language, mode and AI setting.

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
core/      text.py (tokenizer), embed.py, bm25.py, search.py, negation.py, conditions.py (field suggestions, CTIS names),
           schema.py + schema.json (PatientProfile), parse.py, demographics.py (age/sex/region regex),
           glossary.py + glossary_el.md, translate.py (Opus-MT, Ollama client)
api/       app.py (FastAPI: /status, /parse, /search, /trial/{id}, /simplify, /model), simplify.py, models.py (Ollama), locales.py
web/       index.html, app.js, styles.css, favicon.svg, locales/strings.md → {el,en}.json
web/engine/  the search engine in JavaScript for the static site (text, negation, demographics, glossary, parse,
           search, engine.js = the /api answers), pack.js + pack-worker.js (the search pack);
           web/vendor/snowball/ English + Greek stemmers (official, BSD)
pages/     build.py (static site → _site/, with data/lexicon.json exported from the Python modules, and the search
           pack's pack.json + runtime), parity.py (Python's answers for the JavaScript engine; tests/test_engine_parity.py),
           pack.py + pack-requirements.txt (builds the search pack's model files), search_pack.json (their SHA-256
           and where they're published), publish_pack.py (uploads them to Hugging Face), hosted.py (checks what is served)
.github/workflows/site.yml   weekly refresh + deploy to GitHub Pages (§10 step 6d)
evals/     TREC topics + Greek translations, hand-written queries + grades, profiles_gold.md, run_eval.py, run_parse.py, reports
```

## 10. Build order

1. **Data download:** both sources → merged SQLite with status tags
2. **Index + search core**, tested from the command line
3. **Eval harness:** runs A–D
4. **Parsing:** Qwen 4B + Pydantic vs the no-LLM fallback (incl. LLM vs no-LLM negation). Done (§5, §6)
5. **FastAPI + HTML UI** with both toggles, detail view and LLM on/off. Done (§7)
6. **GitHub Pages:** JS search over the same index files, in-browser models

### Step 6: static site on GitHub Pages (decided 2026-11-29, measured in §6 step 6a)

- **Hosting:** the repository is public and the site is served by GitHub Pages, so anyone can check the privacy claims in the code.
- **Trial data: one bundle per status shard.** `open` (1,006 trials) loads in full, about 3.7 MB compressed (records 2.3 MB, BM25 0.4 MB, int8 vectors 1.7 MB); `closed` (~12 MB) only when "include closed trials" is ticked. No per-trial detail files: GitHub's server logs would show which trial files each visitor opened, which reveals health interests.
- **Search code: a JavaScript port of `core/`** (tokenizer, BM25, int8 vectors, RRF, filters, matched terms, notices, negation, age/sex/region regex, glossary including written-out terms). Python exports the expected output for every eval query and a Node test checks that the JavaScript gives identical rankings and fields. The same `web/` page calls the local API when served by the app and the in-browser engine on Pages.
- **Default: no model**, with glossary matching of written-out Greek terms.
- **Optional search pack (shown as the AI Natural Language Search Option), 414 MB with the tokenizer files:** Opus-MT `tc-big-el-en` 8-bit (encoder 137 MB + merged decoder 164 MB, greedy decoding) and the MedCPT query encoder 8-bit (110 MB), run by Transformers.js / onnxruntime-web (WebAssembly, one thread). Exported with the Transformers.js 3.7.6 conversion settings; the `tc-big-el-en` checkpoint needs its shared embeddings restored before export (transformers 4.x copies the stale `lm_head` into them, which gives gibberish). Hosted on Hugging Face at pinned revisions; the SHA-256 of every file is pinned in the site and checked after download. The conversion script is `pages/pack.py`.
- **Pack storage, the user's choice** (UI in §7): use it for this visit only (kept in memory, gone when the tab closes, downloaded again next time), or save it in this browser for future searches (with a delete button).
- **Weekly refresh:** a scheduled GitHub Action downloads both registries, rebuilds the index and deploys the site. The last good CTIS download and the embedding cache are kept as GitHub Release assets. If CTIS blocks the job (it returned 403 once during development), the last good CTIS data is kept, ClinicalTrials.gov is still refreshed, and the footer shows each source's date. GitHub disables scheduled workflows after 60 days without repository activity, so the job needs a keep-alive. EMA's reuse and attribution terms for CTIS data must be checked before launch.
- **Order:** 6a eval (done) → 6b JavaScript engine + parity tests, no-model site → 6c search pack → 6d refresh Action + Pages → 6e (later) Qwen on WebGPU, desktop only.
- **6b, done:** `web/engine/` ports the tokenizer, BM25, int8 vectors, RRF, filters, matched terms, notices, negation, age/sex/region and the glossary (abbreviations + written-out terms); `core/parse.parse_no_model` is the Python reference of the no-model parser. `python -m pages.build` writes `_site/`: the same page in browser mode, the index shards and `data/lexicon.json`, every word list exported from Python (stopwords, biomarkers, negation triggers, glossary, city dictionary), so the two engines share their data. The stemmers are the official Snowball JavaScript output (3.2.0; English and Greek are unchanged since the Python package's 3.1.1). **Parity:** `tests/test_engine_parity.py` runs ~300 descriptions (eval sets + edge cases), 453 searches (incl. the labelled profiles, for notices), every criterion of the open trials and every word of the index through both engines: all identical, including scores (BM25 is computed in float32 exactly as numpy does) and ties. Searches with MedCPT vectors (step 6c) gave the same top 20 on 8 of 8 tests. On a Mac: parse < 1 s, the first search 0.1 s (loads the open shard), then 10 ms.
- **6c, done:** `pages/pack.py` builds the pack from the original checkpoints in its own pinned environment (`pages/pack-requirements.txt`): download at the pinned revisions, restore the Opus-MT embeddings, optimum export, onnxruntime 8-bit quantization, the browser's tokenizer files, a README per model (license, attribution, list of changes) and `pages/search_pack.json` (size + SHA-256 of all 17 files, 414 MB). Each `.onnx` file keeps its weights beside it in `<name>.onnx_data` (ONNX external data, written by `split_weights`, the tensors checked identical): see memory below. Rebuilding gives byte-identical files (the merged decoder's tensor names follow Python's set order, so it runs with `PYTHONHASHSEED=0`); the encoder and MedCPT are byte-identical to the files evaluated in 6a, the merged decoder has the same 283 weight tensors and gives bit-identical outputs. Licenses allow it: Opus-MT tc-big-el-en is CC-BY-4.0 (shared with attribution and the changes listed), MedCPT is public domain (NCBI asks for a citation, included); the converter libraries are used, not copied. Opus-MT's Greek tokenizer can't be one `tokenizer.json`: 26 source pieces are missing from the model's vocabulary (e.g. "Ρ") and Python maps them to `<unk>`, while characters SentencePiece doesn't know (e.g. "=") keep the vocabulary's id; so the pack has the source SentencePiece model as a Unigram tokenizer plus the vocabulary, looked up by piece text, as MarianTokenizer does. **In the browser** (`web/engine/pack.js` + `pack-worker.js`, Transformers.js 3.7.6 with ONNX Runtime Web, fetched from npm by `pages/build.py` and checked against the registry's sha512): a worker downloads each file with `cache: no-store`, checks size and SHA-256, keeps it in memory or Cache Storage, and Transformers.js reads the files only from there (remote loading off). The page shows the note in step 2 for Greek descriptions analysed without the pack, and the header button opens the pack dialog (on/off, saved size, delete). With the pack, a description is parsed as in the local app's no-LLM mode (`parseTranslated`, parity-tested against `core.parse.parse` with a stand-in translator) and searches add MedCPT vectors. **Checks** (`tests/test_pack_e2e.py`, headless Chromium): the translator's input ids equal MarianTokenizer's on 3,000+ eval sentences and Greek trial texts; MedCPT vectors match onnxruntime's within the 8-bit model's own spread (cosine > 0.995; Python alone gives 0.998 between one query and a batch); all 156 eval descriptions translated in the browser score the same as in Python (hand-written 0.712 vs 0.711, TREC Greek 0.448 vs 0.441, both differences not significant; 94 of 156 translations identical word for word, the rest differ where WebAssembly rounds a near-tie the other way); the page flows (this visit, save, load saved without downloading, delete, not now, cancel, a corrupted file refused) with every request going to the site and none carrying the description. Headless Chromium on the Mac: loading 2 s, 0.5 s per sentence (one thread). **Memory (2026-12):** an iPhone reloaded the page while the models loaded or translated: iOS ends a tab that uses too much memory, and WebAssembly memory never shrinks, so its high-water mark is what counts. A single-file ONNX model is copied about three times while ONNX Runtime loads it; with external data the weights are copied once. The worker now also loads one model at a time, drops each file from memory once ONNX Runtime has it, and encodes 8 queries at a time instead of 32. Measured with Playwright (WebAssembly memory after loading → after translating; the same in Chromium and WebKit): before 977 → 1,173 MB, after 592 → 829 MB; the browser process's peak while loading fell from 1.64 to 1.52 GB in WebKit and from ~2.3 to ~1.7 GB in Chromium (`test_memory` keeps it under 700 / 900 MB). Encoding adds nothing; translation adds ~240 MB. A phone may still not have enough, so the page notices: while the models are loading or loaded it keeps `pack_running` in localStorage, cleared on `pagehide`; if the next load finds it, the browser ended the page, so the page says so, sets `pack_memory=low` and doesn't start saved models by itself any more (the user can still turn them on; a visit where they load and the page closes normally clears it). On iPhone and iPad (also iPadOS's desktop user agent) the first-visit dialog warns in one line. Tested by killing the Chromium page process (`test_page_ended_with_the_models_loaded`).
- **6d, built; models and data published, site not yet deployed:**
  - **Search pack on Hugging Face:** one public model repo (`vashqu/ariadne-search-pack`) with the 17 files, a model card and LICENSE.md (both licenses). `pages/publish_pack.py` checks the local files against `search_pack.json`, commits exactly those files, checks what Hugging Face serves at that commit and records `hosted` (repo, commit, URL) in `search_pack.json`. `pages/build.py` then builds the site with the pack downloaded from `https://huggingface.co/<repo>/resolve/<commit>/`, never from a branch. Hugging Face allows cross-origin downloads (huggingface.co redirects to its CDN, both send `Access-Control-Allow-Origin`), and its redirect carries each large file's size and SHA-256, so `pages/hosted.py` checks the hosted files every week without downloading 414 MB. The page itself still fetches only from the site (CSP `connect-src 'self'`); the downloads happen in the worker, which Pages serves without a CSP header.
  - **Weekly Action** (`.github/workflows/site.yml`, Mondays 04:17 UTC; also on every push to main without downloading, and on demand): restore the last saved data from the `data` release → download both registries (`python -m ingest --keep-going --min-ratio 0.8`: a registry that fails keeps its last good data; if the trials, or the open trials, drop below 80% of the previous build, nothing is updated) → rebuild the index (only new texts are embedded) → all tests, including the JavaScript engine against Python on the new data → check the hosted pack → build → deploy to Pages → upload the new data as new release assets (`trials-<date>.db`, `embed_cache-<date>.sqlite`), then remove the older copies. Any failure stops before the deploy and the live site stays as it was. Each source's date in the footer is its last complete download (`fetch_log` table), so a week with no changes doesn't look stale. Torch comes from PyTorch's CPU index on Linux (no 2.5 GB of CUDA libraries). Third-party actions are pinned by commit, each job has only the permissions it needs (build: read; deploy: pages; save: contents write; keep-alive: actions write). **Keep-alive:** the scheduled run re-enables its own workflow through the API, so GitHub's 60-day inactivity rule doesn't turn it off, without bot commits.
  - **Dry run** of the build steps on a clean copy (Mac, not the GitHub runner): CTIS 69 new or updated trials, 5,806 trials (1,009 open), 4 new chunks embedded, all tests pass. The parity test runs without the eval data (328 searches instead of 453 without the TREC topics, which the Action downloads).
  - **Published 2026-11-30:** the pack at `huggingface.co/vashqu/ariadne-search-pack`, commit `42e7e9a7985b5e4b13cbc2a3a6bc629883767ecd` (all 14 files checked as served; in headless Chromium the page downloads them from there and translates, every request going to the site, huggingface.co at that commit or Hugging Face's CDN, none carrying the description). Small files redirect to `/api/resolve-cache/…/<commit>/…`, large ones to the CDN. The `data` release holds the data of 2026-11-26; Pages is set to deploy from GitHub Actions. The first push runs the workflow (the first weekly run then refreshes the data). EMA's reuse terms checked 2026-11-30 (§8): reuse allowed with EMA acknowledged; named people removed from both public copies. **Republished 2026-12-14** with the weights as external data (17 files, same 414 MB): commit `6fa8f534ea57b9768c2c9bdd34420461aa5ba0b9`; the old commit stays downloadable, so the live site works until the push.
