# Payment Matcher evaluation

Run: 2026-12-17T16:11:04+00:00. Code version: d40ae99.
Cells show the mean over seeds, with the min to max range in brackets.
Synthetic data designed by the author. Small N. Real bank data will behave differently.

## Val seeds (checked, not tuned case by case): 4, 5, 6, 7, 8

### Tier 1 (545 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 100.0% | 100.0% |
| Wrong-confident rate | 0.0% | 0.0% |
| Auto coverage | 89.6% (86.2 to 93.4) | 93.1% (89.4 to 96.2) |
| Payment exact match | 95.4% (93.6 to 97.2) | 99.8% (99.1 to 100.0) |
| Allocation F1 | 92.9% (90.0 to 95.5) | 99.8% (99.2 to 100.0) |
| Trap handling (sent to review) | n/a | n/a |
| Review recall, top 3 | n/a | 100.0% |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 1.1% (0.0 to 3.5) |

### Tier 2 (807 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 99.6% (98.9 to 100.0) | 99.4% (98.5 to 100.0) |
| Wrong-confident rate | 0.3% (0.0 to 0.7) | 0.5% (0.0 to 1.4) |
| Auto coverage | 64.4% (60.8 to 68.6) | 89.4% (87.8 to 90.7) |
| Payment exact match | 69.4% (66.2 to 74.0) | 98.8% (97.6 to 99.4) |
| Allocation F1 | 57.6% (51.6 to 62.0) | 98.6% (97.6 to 99.6) |
| Trap handling (sent to review) | n/a | n/a |
| Review recall, top 3 | n/a | 97.8% (88.9 to 100.0) |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 2.9% (1.4 to 4.1) |

### Tier 3 (1639 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 97.8% (97.1 to 98.4) | 97.8% (96.1 to 99.4) |
| Wrong-confident rate | 0.9% (0.6 to 1.2) | 1.1% (0.3 to 1.8) |
| Auto coverage | 38.1% (36.3 to 40.5) | 51.2% (46.8 to 53.0) |
| Payment exact match | 44.4% (42.8 to 45.8) | 79.6% (76.6 to 82.1) |
| Allocation F1 | 43.2% (41.1 to 45.8) | 84.2% (80.8 to 85.9) |
| Trap handling (sent to review) | 0.0% | 100.0% |
| Review recall, top 3 | n/a | 85.3% (83.2 to 87.9) |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 18.1% (13.7 to 20.3) |

## Error analysis

### B0, val seeds: top failure categories

- **missed auto (unmatched): lump**: 493
- **unmatched, should be review: partial**: 208
- **unmatched, should be review: short_pay**: 180
- **unmatched, should be review: payer_differs**: 115
- **unmatched, should be review: trap**: 85
- **unmatched, should be review: advance**: 58

### Final (stages 0 to 3), val seeds: top failure categories

- **review without right answer in top 3: partial**: 80
- **missed auto (review): lump**: 62
- **missed auto (review): noref_1to1**: 37
- **missed auto (review): ref_1to1**: 19
- **review without right answer in top 3: payer_differs**: 10
- **wrong auto: lump**: 8
