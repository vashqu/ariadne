# Clinical Trial Searcher (Greece)

Describe a patient in Greek or English and find clinical trials in Greece they might qualify for. Everything runs locally, for free, and the description never leaves your machine.

> Not medical advice. Always check the official registry and talk to a doctor.

See [DESIGN.md](DESIGN.md) for how it works and why.

## Status

- [x] Step 1: download trials from ClinicalTrials.gov + EU CTIS (Greece), merged into SQLite
- [x] Step 2: search index (BM25 + MedCPT vectors + Reciprocal Rank Fusion), command-line search
- [ ] Step 3: evals
- [ ] Step 4: patient-description parsing (Qwen3.5 + Pydantic)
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
uv run python -m evals.run_eval --runs A,A-el,C --include-drafts                     # Greek: Opus-MT
uv run python -m evals.run_eval --runs A,B --translator ollama:qwen3.5:4b --include-drafts  # Greek: Qwen (Ollama)
```

Greek topics live in [evals/topics_el.md](evals/topics_el.md). Mark each one `reviewed: yes` once corrected; drop `--include-drafts` to use only reviewed topics.

Re-running `python -m ingest` refreshes the data. Only CTIS trials updated since the last run are downloaded again.

## Data sources

- [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api): studies with a site in Greece
- [EU CTIS](https://euclinicaltrials.eu): trials with Greece as a member state. Its public API is undocumented and may change. Source: European Medicines Agency.
