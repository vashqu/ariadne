# Eval report — 2026-11-27 21:01

Corpus: 48710 judged TREC trials (101530 chunks), re-fetched from ClinicalTrials.gov (judgments are from the 2021 snapshot). Top 100 results per topic, k=100 per ranking, RRF k=60.

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| A +filters+multi | 125 | 0.498 | 0.353 | 0.368 |  |  |
| C +filters+multi | 125 | 0.455 | 0.320 | 0.339 | 63.0 | 56% |
| B (qwen3.5:4b) +filters+multi | 125 | 0.480 | 0.344 | 0.360 | 65.7 | 62% |

Difference from **A +filters+multi** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| C +filters+multi | -0.043 | [-0.072, -0.016] | -0.029 | [-0.041, -0.018] |
| B (qwen3.5:4b) +filters+multi | -0.018 | [-0.042, +0.008] | -0.008 | [-0.022, +0.005] |
