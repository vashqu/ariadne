# Eval report — 2026-11-28 21:30

125 Greek TREC topics, parsed by the step-4 parser, against the judged TREC corpus. Every run uses age/sex filters (from the original Greek) + multi-query. 'sentences' = translation + each sentence (as in step 3); 'fields' = translation + each condition and biomarker; 'both' = all of them.

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| B step 3 (plain Qwen translation) | 125 | 0.480 | 0.344 | 0.360 |  |  |
| C step 3 (Opus-MT) | 125 | 0.455 | 0.320 | 0.339 |  |  |
| LLM · sentences | 125 | 0.464 | 0.330 | 0.354 |  |  |
| LLM · fields | 125 | 0.492 | 0.374 | 0.408 |  |  |
| LLM · both | 125 | 0.493 | 0.366 | 0.412 |  |  |
| LLM · both · negation rule | 125 | 0.506 | 0.375 | 0.414 |  |  |
| LLM · sentences · negation rule | 125 | 0.472 | 0.339 | 0.356 |  |  |
| LLM · sentences · negation llm | 125 | 0.480 | 0.346 | 0.363 |  |  |
| LLM −glossary · sentences | 125 | 0.465 | 0.329 | 0.355 |  |  |
| No LLM · sentences | 125 | 0.453 | 0.320 | 0.340 |  |  |
| No LLM · sentences · negation rule | 125 | 0.466 | 0.335 | 0.337 |  |  |
| No LLM −glossary · sentences | 125 | 0.455 | 0.320 | 0.339 |  |  |

Difference from **B step 3 (plain Qwen translation)** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| C step 3 (Opus-MT) | -0.025 | [-0.053, +0.001] | -0.021 | [-0.035, -0.009] |
| LLM · sentences | -0.016 | [-0.033, +0.001] | -0.006 | [-0.014, +0.002] |
| LLM · fields | +0.012 | [-0.029, +0.054] | +0.048 | [+0.018, +0.079] |
| LLM · both | +0.013 | [-0.016, +0.044] | +0.052 | [+0.036, +0.069] |
| LLM · both · negation rule | +0.026 | [-0.002, +0.056] | +0.054 | [+0.039, +0.070] |
| LLM · sentences · negation rule | -0.008 | [-0.026, +0.009] | -0.004 | [-0.013, +0.007] |
| LLM · sentences · negation llm | -0.000 | [-0.017, +0.016] | +0.003 | [-0.006, +0.013] |
| LLM −glossary · sentences | -0.015 | [-0.031, +0.001] | -0.005 | [-0.013, +0.003] |
| No LLM · sentences | -0.027 | [-0.054, -0.001] | -0.020 | [-0.034, -0.008] |
| No LLM · sentences · negation rule | -0.014 | [-0.041, +0.011] | -0.023 | [-0.038, -0.009] |
| No LLM −glossary · sentences | -0.025 | [-0.053, +0.001] | -0.021 | [-0.035, -0.009] |
