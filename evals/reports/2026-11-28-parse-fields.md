# Parser eval: field accuracy — 2026-11-28 21:16

Model qwen3.5:4b, prompt v3. Labels: evals/profiles_gold.md (native-speaker reviewed). Cells: correct/labelled for age, sex, region, stage, ECOG, prior lines; precision / recall for lists (word-overlap matching). 'Invented age·sex': a value where the text states none.

**Greek queries · patient** (15 descriptions)

| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | Prior treatments P / R | Negated P / R | Invented age·sex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM | 12/12 | 6/8 | 4/4 | 2/2 | — | 1/1 | 1.00 / 0.71 | 1.00 / 0.50 | 0.75 / 0.88 | 1.00 / 1.00 | 0 |
| LLM −glossary | 12/12 | 6/8 | 4/4 | 2/2 | — | 1/1 | 1.00 / 0.71 | 1.00 / 0.50 | 0.75 / 0.88 | 1.00 / 1.00 | 0 |
| No LLM | 12/12 | 6/8 | 4/4 | 0/2 | — | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 0.00 / 0.00 | 0 |
| No LLM −glossary | 12/12 | 6/8 | 4/4 | 0/2 | — | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 0.00 / 0.00 | 0 |

**Greek queries · clinician** (16 descriptions)

| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | Prior treatments P / R | Negated P / R | Invented age·sex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM | 16/16 | 16/16 | — | 3/5 | 3/3 | 1/1 | 1.00 / 0.88 | 0.93 / 0.71 | 0.89 / 0.68 | 1.00 / 1.00 | 0 |
| LLM −glossary | 16/16 | 16/16 | — | 3/5 | 3/3 | 1/1 | 0.86 / 0.62 | 0.93 / 0.67 | 0.68 / 0.64 | 1.00 / 0.80 | 0 |
| No LLM | 16/16 | 16/16 | — | 0/5 | 0/3 | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 1.00 / 0.60 | 0 |
| No LLM −glossary | 16/16 | 16/16 | — | 0/5 | 0/3 | 0/1 | — / 0.00 | — / 0.00 | — / 0.00 | 1.00 / 0.60 | 0 |

**TREC (Greek)** (125 descriptions)

| Mode | Age | Sex | Region | Stage | ECOG | Lines | Conditions P / R | Biomarkers P / R | Prior treatments P / R | Negated P / R | Invented age·sex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM | 125/125 | 125/125 | — | 3/7 | — | — | 0.84 / 0.54 | 0.65 / 0.48 | 0.70 / 0.60 | 0.66 / 0.77 | 0 |
| LLM −glossary | 125/125 | 125/125 | — | 4/7 | — | — | 0.81 / 0.52 | 0.65 / 0.48 | 0.66 / 0.60 | 0.63 / 0.74 | 0 |
| No LLM | 125/125 | 125/125 | — | 0/7 | — | — | — / 0.00 | — / 0.00 | — / 0.00 | 0.30 / 0.43 | 0 |
| No LLM −glossary | 125/125 | 125/125 | — | 0/7 | — | — | — / 0.00 | — / 0.00 | — / 0.00 | 0.30 / 0.42 | 0 |

## Negation: LLM vs rule-based detector

| Negated findings | Greek queries · patient P / R / F1 | Greek queries · clinician P / R / F1 | TREC (Greek) P / R / F1 |
|---|---|---|---|
| LLM (Qwen's list) | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 0.66 / 0.77 / 0.71 |
| Rule detector on Qwen's translation | 0.00 / 0.00 / — | 1.00 / 0.60 / 0.75 | 0.35 / 0.60 / 0.44 |
| Union: Qwen's list + rule detector on Qwen's translation | 0.25 / 1.00 / 0.40 | 1.00 / 1.00 / 1.00 | 0.51 / 0.86 / 0.64 |
| Rule detector on Opus-MT's translation (no-LLM mode) | 0.00 / 0.00 / — | 1.00 / 0.60 / 0.75 | 0.30 / 0.43 / 0.35 |

## LLM reliability

- Qwen calls cached: 685 (1 retries after invalid JSON). Fallbacks to the no-LLM mode in the LLM run: 0 of 156.
- Time per first call: mean 15.0 s, max 43.2 s (Ollama alone, MLX runner, 16 GB M-series Mac).
