# Eval report — 2026-11-27 15:38

Corpus: 48710 judged TREC trials (101530 chunks), re-fetched from ClinicalTrials.gov (judgments are from the 2021 snapshot). Top 100 results per topic, k=100 per ranking, RRF k=60.

| Run | Topics | nDCG@10 | P@10 (eligible) | Recall@100 (eligible) | chrF | Key terms kept |
|---|---|---|---|---|---|---|
| A | 125 | 0.453 | 0.290 | 0.267 |  |  |
| A-filter | 125 | 0.491 | 0.342 | 0.323 |  |  |
| A-multi | 125 | 0.464 | 0.306 | 0.326 |  |  |
| A-filter-multi | 125 | 0.498 | 0.353 | 0.368 |  |  |

Difference from **A** on the same topics (nDCG@10, mean and 95% paired bootstrap interval; an interval that excludes 0 is a real difference):

| Run | Δ nDCG@10 | 95% interval | Δ Recall@100 | 95% interval |
|---|---|---|---|---|
| A-filter | +0.038 | [+0.021, +0.057] | +0.056 | [+0.042, +0.073] |
| A-multi | +0.011 | [-0.022, +0.041] | +0.059 | [+0.041, +0.079] |
| A-filter-multi | +0.045 | [+0.011, +0.077] | +0.101 | [+0.081, +0.121] |
