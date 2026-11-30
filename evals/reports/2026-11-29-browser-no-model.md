# Browser version (step 6a): no model vs search pack — 2026-11-29 23:56

See evals/run_browser.py for the configurations. Δ columns compare each run with the first row (paired bootstrap, 95% interval).

## Hand-written Greek queries (31, real index, open trials)

Native-speaker grades; unjudged results count as not relevant (see judged share below).

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| Reference · Opus-MT float32 4 beams + MedCPT float32 | 31 | 0.707 | 0.423 | 0.993 |  |  |
| No model · Greek as typed | 31 | 0.378 | 0.226 | 0.534 |  |  |
| No model · glossary abbreviations → English | 31 | 0.459 | 0.277 | 0.665 |  |  |
| No model · glossary abbreviations + written-out terms → English | 31 | 0.548 | 0.332 | 0.972 |  |  |
| No model · glossary + official CTIS condition names → English | 31 | 0.577 | 0.345 | 0.978 |  |  |

Difference from **Reference · Opus-MT float32 4 beams + MedCPT float32** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| No model · Greek as typed | -0.329 | [-0.427, -0.239] | -0.459 | [-0.587, -0.336] |
| No model · glossary abbreviations → English | -0.248 | [-0.355, -0.148] | -0.328 | [-0.468, -0.194] |
| No model · glossary abbreviations + written-out terms → English | -0.160 | [-0.244, -0.084] | -0.022 | [-0.050, +0.000] |
| No model · glossary + official CTIS condition names → English | -0.131 | [-0.215, -0.056] | -0.015 | [-0.043, +0.012] |


Share of the top 10 that was judged (unjudged counts as not relevant):

- Reference · Opus-MT float32 4 beams + MedCPT float32: 76%
- No model · Greek as typed: 85%
- No model · glossary abbreviations → English: 83%
- No model · glossary abbreviations + written-out terms → English: 75%
- No model · glossary + official CTIS condition names → English: 75%

## Greek TREC topics (125, judged TREC corpus)



| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| Reference · Opus-MT float32 4 beams + MedCPT float32 | 125 | 0.466 | 0.335 | 0.337 |  |  |
| No model · Greek as typed | 125 | 0.202 | 0.153 | 0.143 |  |  |
| No model · glossary abbreviations → English | 125 | 0.197 | 0.145 | 0.150 |  |  |
| No model · glossary abbreviations + written-out terms → English | 125 | 0.231 | 0.174 | 0.172 |  |  |
| No model · glossary + official CTIS condition names → English | 125 | 0.228 | 0.169 | 0.171 |  |  |

Difference from **Reference · Opus-MT float32 4 beams + MedCPT float32** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| No model · Greek as typed | -0.264 | [-0.315, -0.210] | -0.195 | [-0.230, -0.158] |
| No model · glossary abbreviations → English | -0.269 | [-0.317, -0.217] | -0.187 | [-0.222, -0.154] |
| No model · glossary abbreviations + written-out terms → English | -0.235 | [-0.288, -0.179] | -0.165 | [-0.202, -0.129] |
| No model · glossary + official CTIS condition names → English | -0.238 | [-0.289, -0.188] | -0.166 | [-0.204, -0.130] |

Translation quality, chrF against the English original:

- Reference: Opus-MT float32, 4 beams: 63.2

## No model: written-out terms vs + CTIS names

- **No model · glossary + official CTIS condition names → English** vs **No model · glossary abbreviations + written-out terms → English**: ndcg@10 +0.029 [+0.000, +0.072]; recall@100 +0.007 [+0.000, +0.020]
- **No model · glossary + official CTIS condition names → English** vs **No model · glossary abbreviations + written-out terms → English**: ndcg@10 -0.003 [-0.026, +0.019]; recall@100 -0.001 [-0.008, +0.007]
