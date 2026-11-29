# Eval report — 2026-11-28 21:30

31 hand-written Greek queries against the real Greek index (open trials), graded by a native speaker. The judging pool holds the top 10 of the step-3 runs and of the step-4 parser runs (prompt v2, pooled with --pool); unjudged results count as not relevant (see judged share).

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| B step 3 (plain Qwen translation) | 31 | 0.686 | 0.416 | 0.996 |  |  |
| C step 3 (Opus-MT) | 31 | 0.643 | 0.387 | 0.975 |  |  |
| LLM · sentences | 31 | 0.729 | 0.439 | 1.000 |  |  |
| LLM · fields | 31 | 0.724 | 0.419 | 1.000 |  |  |
| LLM · both | 31 | 0.737 | 0.426 | 1.000 |  |  |
| LLM · both · negation rule | 31 | 0.738 | 0.426 | 1.000 |  |  |
| LLM · sentences · negation rule | 31 | 0.724 | 0.439 | 1.000 |  |  |
| LLM · sentences · negation llm | 31 | 0.702 | 0.429 | 0.967 |  |  |
| LLM −glossary · sentences | 31 | 0.686 | 0.410 | 0.993 |  |  |
| No LLM · sentences | 31 | 0.712 | 0.419 | 0.993 |  |  |
| No LLM · sentences · negation rule | 31 | 0.708 | 0.423 | 0.993 |  |  |
| No LLM −glossary · sentences | 31 | 0.643 | 0.387 | 0.975 |  |  |

Difference from **B step 3 (plain Qwen translation)** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| C step 3 (Opus-MT) | -0.043 | [-0.115, +0.025] | -0.021 | [-0.063, +0.004] |
| LLM · sentences | +0.043 | [-0.001, +0.089] | +0.004 | [+0.000, +0.009] |
| LLM · fields | +0.038 | [-0.021, +0.097] | +0.004 | [+0.000, +0.009] |
| LLM · both | +0.051 | [-0.001, +0.108] | +0.004 | [+0.000, +0.009] |
| LLM · both · negation rule | +0.052 | [-0.003, +0.110] | +0.004 | [+0.000, +0.009] |
| LLM · sentences · negation rule | +0.037 | [-0.008, +0.085] | +0.004 | [+0.000, +0.009] |
| LLM · sentences · negation llm | +0.016 | [-0.045, +0.071] | -0.030 | [-0.100, +0.008] |
| LLM −glossary · sentences | -0.001 | [-0.036, +0.037] | -0.004 | [-0.017, +0.006] |
| No LLM · sentences | +0.025 | [-0.021, +0.073] | -0.003 | [-0.020, +0.008] |
| No LLM · sentences · negation rule | +0.022 | [-0.026, +0.073] | -0.003 | [-0.020, +0.008] |
| No LLM −glossary · sentences | -0.043 | [-0.115, +0.025] | -0.021 | [-0.063, +0.004] |

Share of the top 10 that was judged (unjudged counts as not relevant):

- B step 3 (plain Qwen translation): 78%
- C step 3 (Opus-MT): 81%
- LLM · sentences: 79%
- LLM · fields: 74%
- LLM · both: 75%
- LLM · both · negation rule: 75%
- LLM · sentences · negation rule: 78%
- LLM · sentences · negation llm: 78%
- LLM −glossary · sentences: 79%
- No LLM · sentences: 77%
- No LLM · sentences · negation rule: 76%
- No LLM −glossary · sentences: 81%
