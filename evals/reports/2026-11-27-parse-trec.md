# Eval report — 2026-11-28 00:07

125 Greek TREC topics, parsed by the step-4 parser, against the judged TREC corpus. Every run uses age/sex filters (from the original Greek) + multi-query. 'sentences' = translation + each sentence (as in step 3); 'fields' = translation + each condition and biomarker; 'both' = all of them.

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| B step 3 (plain Qwen translation) | 125 | 0.480 | 0.344 | 0.360 |  |  |
| C step 3 (Opus-MT) | 125 | 0.455 | 0.320 | 0.339 |  |  |
| LLM · sentences | 125 | 0.466 | 0.334 | 0.354 |  |  |
| LLM · fields | 125 | 0.474 | 0.351 | 0.407 |  |  |
| LLM · both | 125 | 0.497 | 0.370 | 0.413 |  |  |
| LLM · sentences · negation rule | 125 | 0.480 | 0.339 | 0.358 |  |  |
| LLM · sentences · negation llm | 125 | 0.481 | 0.342 | 0.359 |  |  |
| LLM −glossary · sentences | 125 | 0.457 | 0.324 | 0.352 |  |  |
| No LLM · sentences | 125 | 0.453 | 0.320 | 0.340 |  |  |
| No LLM · sentences · negation rule | 125 | 0.466 | 0.335 | 0.337 |  |  |
| No LLM −glossary · sentences | 125 | 0.455 | 0.320 | 0.339 |  |  |

Difference from **B step 3 (plain Qwen translation)** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| C step 3 (Opus-MT) | -0.025 | [-0.053, +0.001] | -0.021 | [-0.035, -0.009] |
| LLM · sentences | -0.013 | [-0.032, +0.004] | -0.005 | [-0.014, +0.003] |
| LLM · fields | -0.005 | [-0.051, +0.042] | +0.047 | [+0.017, +0.078] |
| LLM · both | +0.017 | [-0.014, +0.050] | +0.053 | [+0.035, +0.072] |
| LLM · sentences · negation rule | +0.001 | [-0.015, +0.017] | -0.002 | [-0.011, +0.008] |
| LLM · sentences · negation llm | +0.001 | [-0.018, +0.020] | -0.001 | [-0.010, +0.008] |
| LLM −glossary · sentences | -0.023 | [-0.039, -0.007] | -0.008 | [-0.015, -0.001] |
| No LLM · sentences | -0.027 | [-0.054, -0.001] | -0.020 | [-0.034, -0.008] |
| No LLM · sentences · negation rule | -0.014 | [-0.041, +0.011] | -0.023 | [-0.038, -0.009] |
| No LLM −glossary · sentences | -0.025 | [-0.053, +0.001] | -0.021 | [-0.035, -0.009] |
