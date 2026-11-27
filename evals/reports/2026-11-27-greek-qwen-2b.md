# Eval report — 2026-11-27 20:18

Corpus: 48710 judged TREC trials (101530 chunks), re-fetched from ClinicalTrials.gov (judgments are from the 2021 snapshot). Top 100 results per topic, k=100 per ranking, RRF k=60.

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| A | 125 | 0.453 | 0.290 | 0.267 |  |  |
| C | 125 | 0.404 | 0.260 | 0.248 | 63.0 | 56% |
| B (qwen3.5:2b) | 125 | 0.407 | 0.259 | 0.258 | 62.6 | 54% |

Difference from **A** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| C | -0.049 | [-0.074, -0.024] | -0.019 | [-0.036, -0.002] |
| B (qwen3.5:2b) | -0.047 | [-0.077, -0.016] | -0.009 | [-0.024, +0.007] |
