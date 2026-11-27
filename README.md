# Clinical Trial Searcher (Greece)

Describe a patient in Greek or English and find clinical trials in Greece they might qualify for. Everything runs locally, for free, and the description never leaves your machine.

> Not medical advice. Always check the official registry and talk to a doctor.

See [DESIGN.md](DESIGN.md) for how it works and why.

## Status

- [x] Step 1: download trials from ClinicalTrials.gov + EU CTIS (Greece), merged into SQLite
- [x] Step 2: search index (BM25 + MedCPT vectors + Reciprocal Rank Fusion), command-line search
- [x] Step 3: evals (TREC English + Greek, hand-written Greek queries; LLM vs no-LLM negation moves to step 4)
- [ ] Step 4: patient-description parsing (Qwen3.5 4B + Pydantic)
- [ ] Step 5: web UI (FastAPI + HTML)

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python -m ingest              # download both registries and build data/trials.db (~15 min first run)
uv run python -m ingest --skip-fetch # rebuild the merged table from already-downloaded data
uv run python -m index               # build data/index/ (first run downloads MedCPT and embeds, ~15 min; then cached)
uv run pytest                        # tests
```

Search from the command line (English for now; Greek needs the translation step):

```bash
uv run python -m core.search "62 year old woman, HR+/HER2- metastatic breast cancer, no brain metastases" \
    --age 62 --sex female --region attica -n 10
```

Options: `--phase 3`, `--include-closed`, `--term "<extra key term>"` (repeatable), `-k` candidates per ranking, `-n` results shown, `--json`.

## Evals

Retrieval quality is measured on TREC Clinical Trials 2021 + 2022 (125 patient descriptions with expert judgments). See DESIGN.md §6.

```bash
uv run python -m evals.trec                                   # once: fetch the ~49k judged trials, build data/evals/index/ (~2 h)
uv run python -m evals.run_eval                               # English runs → evals/reports/<date>.md
uv run python -m evals.run_eval --runs A,A-el,C,B --translator ollama:qwen3.5:4b --filters --multi  # Greek runs
uv run python -m evals.greek_queries pool                     # hand-written Greek queries → judging sheet
uv run python -m evals.greek_queries eval                     # score them once graded
```

Greek topics live in [evals/topics_el.md](evals/topics_el.md) (all 125 reviewed by a native speaker). Only `reviewed: yes` topics are used unless `--include-drafts` is passed. Hand-written queries are in [evals/greek_queries.md](evals/greek_queries.md), their grades in [evals/greek_judgments.md](evals/greek_judgments.md). Reports go to [evals/reports/](evals/reports/).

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
- **Opus-MT** is the fallback: −0.043 nDCG@10 and −0.029 Recall@100 vs English (both real), but it's small and needs no LLM. Its errors (abbreviations left as letters, "τρόμος" → "fright") are what the step-4 Greek glossary fixes.
- **On 31 hand-written Greek queries** (15 colloquial, 16 clinician shorthand, real Greek index, graded by a native speaker), the ranking is the same: English intent 0.777, Qwen 4B 0.707, Opus-MT 0.658, untranslated Greek 0.264 nDCG@10. Qwen 4B vs the English intent is not significant (−0.070, −0.146 to +0.006); Opus-MT is (−0.119, −0.208 to −0.035).
- **Speed** (one ~170-word description, M-series Mac, Ollama alone): 2B 13.8 s, 4B 21.3 s, 9B 33.2 s.
- **Age and sex are read from the original Greek, never from the translation:** Qwen sometimes flips sex on shorthand ("Α 55 ετών", a man, became "F 55 years old").

2B, 9B and e5 are no longer installed or in the code; their numbers come from the saved reports. Details and per-run reports: [DESIGN.md](DESIGN.md) §5–6, [evals/reports/](evals/reports/).

Re-running `python -m ingest` refreshes the data. Only CTIS trials updated since the last run are downloaded again.

## Data sources

- [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api): studies with a site in Greece
- [EU CTIS](https://euclinicaltrials.eu): trials with Greece as a member state. Its public API is undocumented and may change. Source: European Medicines Agency.
