# Eval report — 2026-11-27 21:19

31 hand-written Greek queries against the real Greek index (open trials), judged by a native speaker on a pool of the top 10 from 4 runs. Unjudged results count as not relevant. All translated runs use age/sex filters + multi-query.

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| A-intent (English intent) | 31 | 0.777 | 0.429 | 1.000 |  |  |
| A-el (Greek as-is) | 31 | 0.264 | 0.168 | 0.548 |  |  |
| C (Opus-MT) | 31 | 0.658 | 0.384 | 0.983 |  |  |
| B (qwen3.5:4b) | 31 | 0.707 | 0.419 | 1.000 |  |  |
| A-intent (English intent) [patient] | 15 | 0.814 | 0.447 | 1.000 |  |  |
| A-el (Greek as-is) [patient] | 15 | 0.153 | 0.093 | 0.341 |  |  |
| C (Opus-MT) [patient] | 15 | 0.708 | 0.420 | 1.000 |  |  |
| B (qwen3.5:4b) [patient] | 15 | 0.740 | 0.453 | 1.000 |  |  |
| A-intent (English intent) [clinician] | 16 | 0.742 | 0.412 | 1.000 |  |  |
| A-el (Greek as-is) [clinician] | 16 | 0.367 | 0.238 | 0.755 |  |  |
| C (Opus-MT) [clinician] | 16 | 0.611 | 0.350 | 0.967 |  |  |
| B (qwen3.5:4b) [clinician] | 16 | 0.677 | 0.388 | 1.000 |  |  |

Difference from **A-intent (English intent)** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| A-el (Greek as-is) | -0.513 | [-0.637, -0.379] | -0.452 | [-0.573, -0.326] |
| C (Opus-MT) | -0.119 | [-0.208, -0.035] | -0.017 | [-0.050, +0.000] |
| B (qwen3.5:4b) | -0.070 | [-0.146, +0.006] | +0.000 | [+0.000, +0.000] |
| A-intent (English intent) [patient] | +0.000 | [+0.000, +0.000] | +0.000 | [+0.000, +0.000] |
| A-el (Greek as-is) [patient] | -0.661 | [-0.791, -0.518] | -0.659 | [-0.798, -0.508] |
| C (Opus-MT) [patient] | -0.106 | [-0.193, -0.014] | +0.000 | [+0.000, +0.000] |
| B (qwen3.5:4b) [patient] | -0.074 | [-0.184, +0.038] | +0.000 | [+0.000, +0.000] |
| A-intent (English intent) [clinician] | +0.000 | [+0.000, +0.000] | +0.000 | [+0.000, +0.000] |
| A-el (Greek as-is) [clinician] | -0.375 | [-0.555, -0.193] | -0.245 | [-0.387, -0.116] |
| C (Opus-MT) [clinician] | -0.131 | [-0.281, +0.013] | -0.033 | [-0.100, +0.000] |
| B (qwen3.5:4b) [clinician] | -0.066 | [-0.166, +0.028] | +0.000 | [+0.000, +0.000] |
