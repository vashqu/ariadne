# Parser eval: field accuracy — 2026-11-27 23:54

Model qwen3.5:4b, prompt v1. Labels: evals/profiles_gold.md (native-speaker reviewed). Cells: correct/labelled for age, sex, region, stage, ECOG, prior lines; precision / recall for lists (word-overlap matching). 'Invented age·sex': a value where the text states none.

**Greek queries · patient** (15 descriptions)

| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | Prior treatments P / R | Negated P / R | Invented age·sex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM | 12/12 | 6/8 | 4/4 | 0/2 | — | 1/1 | 1.00 / 0.71 | 1.00 / 0.50 | 0.75 / 0.88 | 1.00 / 1.00 | 0 |
| LLM −glossary | 12/12 | 6/8 | 4/4 | 0/2 | — | 1/1 | 1.00 / 0.71 | 1.00 / 0.50 | 0.75 / 0.88 | 1.00 / 1.00 | 0 |
| No LLM | 12/12 | 6/8 | 4/4 | 0/2 | — | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 0.00 / 0.00 | 0 |
| No LLM −glossary | 12/12 | 6/8 | 4/4 | 0/2 | — | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 0.00 / 0.00 | 0 |

**Greek queries · clinician** (16 descriptions)

| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | Prior treatments P / R | Negated P / R | Invented age·sex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM | 16/16 | 16/16 | — | 1/5 | 3/3 | 1/1 | 1.00 / 0.88 | 0.88 / 0.71 | 0.82 / 0.64 | 1.00 / 0.40 | 0 |
| LLM −glossary | 16/16 | 16/16 | — | 1/5 | 3/3 | 1/1 | 0.78 / 0.62 | 0.88 / 0.71 | 0.75 / 0.64 | 1.00 / 0.40 | 0 |
| No LLM | 16/16 | 16/16 | — | 0/5 | 0/3 | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 1.00 / 0.60 | 0 |
| No LLM −glossary | 16/16 | 16/16 | — | 0/5 | 0/3 | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 1.00 / 0.60 | 0 |

**TREC (Greek)** (125 descriptions)

| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | Prior treatments P / R | Negated P / R | Invented age·sex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM | 125/125 | 125/125 | — | 0/7 | — | — | 0.80 / 0.54 | 0.64 / 0.55 | 0.72 / 0.56 | 0.73 / 0.67 | 0 |
| LLM −glossary | 125/125 | 125/125 | — | 0/7 | — | — | 0.78 / 0.52 | 0.63 / 0.52 | 0.70 / 0.59 | 0.70 / 0.66 | 0 |
| No LLM | 125/125 | 125/125 | — | 0/7 | — | — | — / 0.00 | — / 0.00 | — / 0.00 | 0.30 / 0.43 | 0 |
| No LLM −glossary | 125/125 | 125/125 | — | 0/7 | — | — | — / 0.00 | — / 0.00 | — / 0.00 | 0.30 / 0.42 | 0 |

## Negation: LLM vs rule-based detector

| Negated findings | Greek queries · patient P / R / F1 | Greek queries · clinician P / R / F1 | TREC (Greek) P / R / F1 |
|---|---|---|---|
| LLM (Qwen's list) | 1.00 / 1.00 / 1.00 | 1.00 / 0.40 / 0.57 | 0.73 / 0.67 / 0.70 |
| Rule detector on Qwen's translation | 0.00 / 0.00 / — | 1.00 / 0.60 / 0.75 | 0.35 / 0.62 / 0.45 |
| Rule detector on Opus-MT's translation (no-LLM mode) | 0.00 / 0.00 / — | 1.00 / 0.60 / 0.75 | 0.30 / 0.43 / 0.35 |

## LLM reliability

- Qwen calls cached: 228 (0 retries after invalid JSON). Fallbacks to the no-LLM mode in the LLM run: 0 of 156.
- Time per first call: mean 16.1 s, max 43.2 s (Ollama alone, MLX runner, 16 GB M-series Mac).
