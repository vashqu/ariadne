# ARIADNE (ΑΡΙΑΔΝΗ)

Clinical trials in Greece, like Ariadne's thread through the labyrinth.

Describe a patient in Greek or English and find clinical trials in Greece they might qualify for. Everything runs locally, for free, and the description never leaves your machine.

> Not medical advice. Always check the official registry and talk to a doctor.

See [DESIGN.md](DESIGN.md) for how it works and why.

## Status

- [x] Step 1: download trials from ClinicalTrials.gov + EU CTIS (Greece), merged into SQLite
- [x] Step 2: search index (BM25 + MedCPT vectors + Reciprocal Rank Fusion), command-line search
- [x] Step 3: evals (TREC English + Greek, hand-written Greek queries; LLM vs no-LLM negation moves to step 4)
- [x] Step 4: patient-description parsing (Qwen3.5 4B + Pydantic, or glossary + Opus-MT without an LLM)
- [x] Step 5: web UI (FastAPI + HTML): Greek and English, patient and clinician views, optional AI
- [ ] Step 6: static version on GitHub Pages: options measured (6a), JavaScript engine (6b), search pack (6c), weekly refresh + deploy built (6d), not yet live

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python -m ingest              # download both registries and build data/trials.db (~15 min first run)
uv run python -m ingest --skip-fetch # rebuild the merged table from already-downloaded data
uv run python -m index               # build data/index/ (first run downloads MedCPT and embeds, ~15 min; then cached)
uv run pytest                        # tests
```

Web app (local only, http://127.0.0.1:8000):

```bash
uv run python -m api                 # opens the browser; the description never leaves this machine
uv run python -m api.locales         # after editing web/locales/strings.md (UI text, Greek reviewed per row)
```

Static site (search runs in the browser; DESIGN §10 step 6):

```bash
uv run python -m pages.build                              # → _site/
python3 -m http.server 8000 --bind 127.0.0.1 -d _site     # try it at http://127.0.0.1:8000
uv run pytest -m parity                                   # the JavaScript engine gives exactly the Python results (~40 s, needs Node)
```

The optional search pack (Greek → English translation and MedCPT, run in the browser; DESIGN §7, §10 step 6c).
`pages/pack.py` rebuilds the published model files from the original checkpoints, in its own pinned environment;
compare the SHA-256 of what it writes with `pages/search_pack.json`:

```bash
uv venv .cache/pack-venv --python 3.12 && uv pip install --python .cache/pack-venv -r pages/pack-requirements.txt
.cache/pack-venv/bin/python -m pages.pack .cache/pack     # → .cache/pack/pack/ (414 MB), pages/search_pack.json
uv run python -m pages.build --pack-dir .cache/pack/pack  # site + pack served from the site itself (local testing)
uv run --with playwright==1.65.2 --with onnxruntime pytest -m pack   # the pack in headless Chromium (~1 min)
```

Publishing (DESIGN §10 step 6d). The pack goes to a Hugging Face model repository, pinned by commit in
`pages/search_pack.json`; from then on `pages.build` uses it by default (`--no-pack` builds without it).
`.github/workflows/site.yml` refreshes the data every Monday, tests, and deploys to GitHub Pages; it keeps the data
between runs in the `data` release.

```bash
.cache/pack-venv/bin/hf auth login                                              # your own token, write access
.cache/pack-venv/bin/python -m pages.publish_pack .cache/pack/pack --repo <user>/ariadne-search-pack
uv run python -m pages.hosted                        # what Hugging Face serves = search_pack.json (--full: download all)
ARIADNE_PACK_HOSTED=1 uv run --with playwright==1.65.2 --with onnxruntime pytest -m pack -k hosted   # in Chromium

# once: the data the first weekly run starts from, then Settings → Pages → Source: GitHub Actions
stamp=$(date -u +%Y-%m-%dT%H%MZ); cp data/trials.db /tmp/trials-$stamp.db; cp data/embed_cache.sqlite /tmp/embed_cache-$stamp.sqlite
gh release create data --title "Data for the weekly refresh" --notes "Kept by .github/workflows/site.yml" \
    --latest=false /tmp/trials-$stamp.db /tmp/embed_cache-$stamp.sqlite
```

Search from the command line:

```bash
# Greek or English, parsed first (translation, age, sex, region, conditions, negated findings ...)
uv run python -m core.search --parse "Η μητέρα μου είναι 68 χρονών, καρκίνος μαστού με μεταστάσεις στα οστά, HER2 αρνητικός. Μένουμε στη Θεσσαλονίκη."
uv run python -m core.search --parse --no-llm "Α 64 ετών, ΜΜΚΠ σταδίου IV, χωρίς εγκεφαλικές μεταστάσεις"   # Opus-MT, no LLM

# English, with filters set by hand
uv run python -m core.search "62 year old woman, HR+/HER2- metastatic breast cancer, no brain metastases" \
    --age 62 --sex female --region attica -n 10

uv run python -m core.parse "Α 71 ετών, ΚΑ με ΚΕ 30%, NYHA III, ΚΜ σε αντιπηκτική αγωγή"   # just the parsed profile
```

Options: `--phase 3`, `--include-closed`, `--term "<extra key term>"` (repeatable), `-k` candidates per ranking, `-n` results shown, `--json`. With `--parse`, `--age`/`--sex`/`--region` override the parsed values.

**Parsing modes** (DESIGN §5): with [Ollama](https://ollama.com) running and `ollama pull qwen3.5:4b` (4.0 GB), Qwen translates and extracts the fields in one call (~15 s), with the Greek abbreviations it finds in [core/glossary_el.md](core/glossary_el.md) as hints. Without it (or with `--no-llm`, or if Ollama isn't running), the abbreviations are written out from the glossary and Opus-MT translates (0.6 GB, downloaded on first use); negated findings come from a rule-based detector. Age, sex and region always come from the original text: region only after "μένω / ζω στη…" or "we live in…". With `--parse`, the search runs the translation, each sentence, and each condition and biomarker as queries.

## Evals

Retrieval quality is measured on TREC Clinical Trials 2021 + 2022 (125 patient descriptions with expert judgments). See DESIGN.md §6.

```bash
uv run python -m evals.trec                                   # once: fetch the ~49k judged trials, build data/evals/index/ (~2 h)
uv run python -m evals.run_eval                               # English runs → evals/reports/<date>.md
uv run python -m evals.run_eval --runs A,A-el,C,B --translator ollama:qwen3.5:4b --filters --multi  # Greek runs
uv run python -m evals.greek_queries pool                     # hand-written Greek queries → judging sheet
uv run python -m evals.greek_queries eval                     # score them once graded
uv run python -m evals.run_parse                              # step 4: parser field accuracy + retrieval (~1 h first run, then cached)
uv run python -m evals.run_parse --pool                       # also add the parser runs' top 10 to the judging sheet
uv run python -m evals.run_browser export                     # step 6a: inputs for the 8-bit browser models
uv run --with onnxruntime python -m evals.run_browser eval --medcpt-q8 <model_quantized.onnx>  # no model vs search pack
```

Greek topics live in [evals/topics_el.md](evals/topics_el.md) (all 125 reviewed by a native speaker). Only `reviewed: yes` topics are used unless `--include-drafts` is passed. Hand-written queries are in [evals/greek_queries.md](evals/greek_queries.md), their grades in [evals/greek_judgments.md](evals/greek_judgments.md), and the hand-labelled profiles for the parser eval in [evals/profiles_gold.md](evals/profiles_gold.md). Reports go to [evals/reports/](evals/reports/).

### Translation models: why Qwen3.5 4B and Opus-MT

Greek descriptions are translated to English before search. Two options ship: **Qwen3.5 4B** (LLM, via Ollama) and **Opus-MT** (`Helsinki-NLP/opus-mt-tc-big-el-en`, no LLM). Everything else we tried is dropped. Numbers are from the 125 TREC topics translated to Greek by hand, with age/sex filters and multi-query, compared with searching the English original (nDCG@10 0.498, Recall@100 0.368). Intervals are 95% paired bootstrap; one that excludes 0 is a real difference.

| Option | Size (download / RAM) | chrF | Key terms kept | nDCG@10 | Recall@100 | vs Qwen 4B (nDCG@10) | Decision |
|---|---|---|---|---|---|---|---|
| **Qwen3.5 4B** | 4.0 / 4.1 GB | 65.7 | 62% | **0.480** | **0.360** | — | **Kept: LLM** |
| Qwen3.5 9B | 7.6 / 7.7 GB | 67.8 | 64% | 0.476 | 0.369 | −0.004 (−0.019 to +0.012) | Dropped: same results, 1.6× slower, 1.9× RAM |
| Qwen3.5 2B | 3.1 / 3.1 GB | 62.6 | 54% | 0.449 | 0.348 | −0.031 (−0.053 to −0.009) | Dropped: worse than 4B, no better than Opus-MT |
| **Opus-MT** | 0.6 GB | 63.0 | 56% | 0.455 | 0.339 | −0.025 (−0.051 to +0.002) | **Kept: no-LLM fallback** |
| multilingual-e5, no translation | 1.0 GB | — | — | 0.087† | 0.041† | — | Dropped: doesn't work |
| No translation (Greek as-is) | 0 | — | — | 0.005 | 0.048 | — | Not an option |

†Vectors only; for comparison, English with MedCPT vectors only scores 0.325 / 0.228.

- **Qwen 4B is within noise of perfect translation:** −0.018 nDCG@10 (−0.042 to +0.008) and −0.008 Recall@100 (−0.022 to +0.005) vs the English original.
- **9B** translates slightly better (chrF +2.1) but finds the same trials (Recall@100 +0.009, −0.000 to +0.019), at 33 s vs 21 s per description and 7.7 vs 4.1 GB of memory. It also can't share a 16 GB Mac's GPU with the embedding model without swapping.
- **2B** loses real nDCG@10 and Recall@100 (−0.012, −0.023 to −0.001) against 4B and is no better than Opus-MT, which is smaller and needs no LLM. So a device that can't run 4B gets the no-LLM mode.
- **Opus-MT** is the fallback: −0.043 nDCG@10 and −0.029 Recall@100 vs English (both real), but it's small and needs no LLM. Its errors (abbreviations left as letters, "τρόμος" → "fright") are what the step-4 Greek glossary targets: on the hand-written queries it lifts Opus-MT from 0.643 to 0.712 nDCG@10 (below).
- **On 31 hand-written Greek queries** (15 colloquial, 16 clinician shorthand, real Greek index, graded by a native speaker), the ranking is the same: English intent 0.777, Qwen 4B 0.707, Opus-MT 0.658, untranslated Greek 0.264 nDCG@10. Qwen 4B vs the English intent is not significant (−0.070, −0.146 to +0.006); Opus-MT is (−0.119, −0.208 to −0.035).
- **Speed** (one ~170-word description, M-series Mac, Ollama alone): 2B 13.8 s, 4B 21.3 s, 9B 33.2 s.
- **Age and sex are read from the original Greek, never from the translation:** Qwen sometimes flips sex on shorthand ("Α 55 ετών", a man, became "F 55 years old").

2B, 9B and e5 are no longer installed or in the code; their numbers come from the saved reports. Details and per-run reports: [DESIGN.md](DESIGN.md) §5–6, [evals/reports/](evals/reports/).

### Parsing: step 4 results

On 156 descriptions labelled by hand (the 31 hand-written queries and the 125 Greek TREC topics; [evals/reports/2026-11-28-parse-fields.md](evals/reports/2026-11-28-parse-fields.md)), the LLM mode never invents an age or sex, reads age correctly in all 153 descriptions that state it and sex in 147 of 149, and lists negated findings with F1 1.00 on the hand-written queries and 0.71 on TREC (the rule detector: 0.75 and 0.44). Qwen returned valid JSON on every description but one, which passed on retry; nothing fell back to the no-LLM mode.

Searching with the parsed profile (shipped: translation + sentences + conditions and biomarkers, negated findings removed) against step 3's plain Qwen translation:

| | TREC nDCG@10 | TREC Recall@100 | Hand-written queries nDCG@10 |
|---|---|---|---|
| Step 3: plain Qwen translation | 0.480 | 0.360 | 0.686 |
| **Parsed profile, LLM** | **0.506** (+0.026, −0.002 to +0.056) | **0.414** (+0.054, +0.039 to +0.070) | **0.738** (+0.052, −0.003 to +0.110) |
| Parsed profile, no LLM (glossary + Opus-MT) | 0.453 | 0.340 | 0.712 |
| Step 3: Opus-MT, no glossary | 0.455 | 0.339 | 0.643 |

The recall gain is real: about 15% more eligible trials in the top 100. The glossary is what makes the no-LLM mode competitive on Greek shorthand; on TREC, which has few abbreviations, it changes nothing. Full numbers and the decisions they led to: [DESIGN.md](DESIGN.md) §5–6.

Re-running `python -m ingest` refreshes the data. Only CTIS trials updated since the last run are downloaded again.

## Data sources

- [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api): studies with a site in Greece
- [EU CTIS](https://euclinicaltrials.eu): trials with Greece as a member state. Its public API is undocumented and may change. Source: European Medicines Agency.

Reuse: EMA allows reproduction with EMA acknowledged as the source ([legal notice](https://www.ema.europa.eu/en/about-us/legal-notice)).
The registries also publish named people (investigators, contacts). The local app keeps them on your machine; the
public site and the `data` release don't (`python -m ingest --no-personal-data`, checked by `python -m ingest.privacy`;
DESIGN §8).

## License

The code is under the [MIT License](LICENSE). Parts that come from others keep their own licenses:

- Snowball stemmers (`web/vendor/snowball/`): BSD, see `COPYING` there.
- AI Natural Language Search Option (the optional models, built by `pages/pack.py`): Opus-MT tc-big-el-en by
  Helsinki-NLP is CC-BY-4.0, and MedCPT by NCBI is public domain. Each model's README lists the attribution and
  the changes made. The browser runtime is Transformers.js (Apache-2.0) with ONNX Runtime Web (MIT).
- Trial data belongs to its registries (see Data sources).
