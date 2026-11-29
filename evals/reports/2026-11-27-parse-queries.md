# Eval report — 2026-11-28 00:07

31 hand-written Greek queries against the real Greek index (open trials), graded by a native speaker. The judging pool came from step-3 runs, so new runs are scored conservatively (see judged share).

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| B step 3 (plain Qwen translation) | 31 | 0.703 | 0.416 | 1.000 |  |  |
| C step 3 (Opus-MT) | 31 | 0.662 | 0.387 | 0.983 |  |  |
| LLM · sentences | 31 | 0.722 | 0.423 | 1.000 |  |  |
| LLM · fields | 31 | 0.715 | 0.390 | 1.000 |  |  |
| LLM · both | 31 | 0.736 | 0.400 | 1.000 |  |  |
| LLM · sentences · negation rule | 31 | 0.708 | 0.423 | 1.000 |  |  |
| LLM · sentences · negation llm | 31 | 0.704 | 0.419 | 1.000 |  |  |
| LLM −glossary · sentences | 31 | 0.688 | 0.400 | 1.000 |  |  |
| No LLM · sentences | 31 | 0.711 | 0.406 | 1.000 |  |  |
| No LLM · sentences · negation rule | 31 | 0.702 | 0.410 | 1.000 |  |  |
| No LLM −glossary · sentences | 31 | 0.662 | 0.387 | 0.983 |  |  |

Difference from **B step 3 (plain Qwen translation)** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| C step 3 (Opus-MT) | -0.042 | [-0.116, +0.031] | -0.017 | [-0.050, +0.000] |
| LLM · sentences | +0.019 | [-0.022, +0.063] | +0.000 | [+0.000, +0.000] |
| LLM · fields | +0.012 | [-0.049, +0.075] | +0.000 | [+0.000, +0.000] |
| LLM · both | +0.032 | [-0.025, +0.094] | +0.000 | [+0.000, +0.000] |
| LLM · sentences · negation rule | +0.005 | [-0.044, +0.058] | +0.000 | [+0.000, +0.000] |
| LLM · sentences · negation llm | +0.001 | [-0.048, +0.054] | +0.000 | [+0.000, +0.000] |
| LLM −glossary · sentences | -0.015 | [-0.039, +0.008] | +0.000 | [+0.000, +0.000] |
| No LLM · sentences | +0.008 | [-0.049, +0.064] | +0.000 | [+0.000, +0.000] |
| No LLM · sentences · negation rule | -0.002 | [-0.068, +0.062] | +0.000 | [+0.000, +0.000] |
| No LLM −glossary · sentences | -0.042 | [-0.116, +0.031] | -0.017 | [-0.050, +0.000] |

Share of the top 10 that was judged (the pool came from step-3 runs; unjudged counts as not relevant):

- B step 3 (plain Qwen translation): 78%
- C step 3 (Opus-MT): 81%
- LLM · sentences: 74%
- LLM · fields: 64%
- LLM · both: 68%
- LLM · sentences · negation rule: 72%
- LLM · sentences · negation llm: 73%
- LLM −glossary · sentences: 74%
- No LLM · sentences: 73%
- No LLM · sentences · negation rule: 72%
- No LLM −glossary · sentences: 81%
