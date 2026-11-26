# Clinical Trial Searcher (Greece)

Describe a patient in Greek or English and find clinical trials in Greece they might qualify for. Everything runs locally, for free, and the description never leaves your machine.

> Not medical advice. Always check the official registry and talk to a doctor.

See [DESIGN.md](DESIGN.md) for how it works and why.

## Status

- [x] Step 1: download trials from ClinicalTrials.gov + EU CTIS (Greece), merged into SQLite
- [ ] Step 2: search index (BM25 + MedCPT vectors + Reciprocal Rank Fusion)
- [ ] Step 3: evals
- [ ] Step 4: patient-description parsing (Qwen3.5 + Pydantic)
- [ ] Step 5: web UI (FastAPI + HTML)

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python -m ingest              # download both registries and build data/trials.db (~15 min first run)
uv run python -m ingest --skip-fetch # rebuild the merged table from already-downloaded data
uv run pytest                        # tests
```

Re-running `python -m ingest` refreshes the data. Only CTIS trials updated since the last run are downloaded again.

## Data sources

- [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api): studies with a site in Greece
- [EU CTIS](https://euclinicaltrials.eu): trials with Greece as a member state. Its public API is undocumented and may change. Source: European Medicines Agency.
