# v2 evaluation, train ledgers

Run 2026-12-18T08:06:30+00:00. Synthetic ledgers from generator v2. Intervals: 95%, bootstrap over ledgers, not payments. Counts beside each value.

## easy: 20 ledgers, 2180 payments

| Metric | v1-code | v2-read | v2-read-automem |
|---|---|---|---|
| auto_precision | 100.0% (100.0% to 100.0%), 2010/2010 | 100.0% (100.0% to 100.0%), 2010/2010 | 100.0% (100.0% to 100.0%), 2011/2011 |
| wrong_confident_rate | 0.0% (0.0% to 0.0%), 0/2180 | 0.0% (0.0% to 0.0%), 0/2180 | 0.0% (0.0% to 0.0%), 0/2180 |
| auto_coverage | 92.2% (91.1% to 93.2%), 2010/2180 | 92.2% (91.1% to 93.2%), 2010/2180 | 92.2% (91.2% to 93.2%), 2011/2180 |
| payment_exact_match | 99.9% (99.7% to 100.0%), 2177/2180 | 99.9% (99.7% to 100.0%), 2177/2180 | 99.9% (99.7% to 100.0%), 2177/2180 |
| trap_handling | n/a | n/a | n/a |
| review_recall_top3 | 97.0% (89.3% to 100.0%), 32/33 | 97.0% (89.3% to 100.0%), 32/33 | 96.9% (88.9% to 100.0%), 31/32 |

Ablation: v2-read over v1-code (reader v2 and payer resolver (prefixes, UPI ID)):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +0.0 points (+0.0 to +0.0)
- payment_exact_match: +0.0 points (+0.0 to +0.0)

Ablation: v2-read-automem over v2-read (identity memory learned from auto matches in the same run):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +0.0 points (+0.0 to +0.1)
- payment_exact_match: +0.0 points (+0.0 to +0.0)

## medium: 20 ledgers, 3230 payments

| Metric | v1-code | v2-read | v2-read-automem |
|---|---|---|---|
| auto_precision | 100.0% (100.0% to 100.0%), 2631/2631 | 100.0% (100.0% to 100.0%), 2631/2631 | 100.0% (100.0% to 100.0%), 2626/2626 |
| wrong_confident_rate | 0.0% (0.0% to 0.0%), 0/3230 | 0.0% (0.0% to 0.0%), 0/3230 | 0.0% (0.0% to 0.0%), 0/3230 |
| auto_coverage | 81.5% (79.6% to 83.4%), 2631/3230 | 81.5% (79.6% to 83.4%), 2631/3230 | 81.3% (79.5% to 83.2%), 2626/3230 |
| payment_exact_match | 97.8% (97.1% to 98.5%), 3160/3230 | 97.8% (97.1% to 98.5%), 3160/3230 | 97.7% (97.0% to 98.3%), 3155/3230 |
| trap_handling | n/a | n/a | n/a |
| review_recall_top3 | 97.6% (95.9% to 99.2%), 371/380 | 97.6% (95.9% to 99.2%), 371/380 | 96.9% (95.0% to 98.5%), 371/383 |

Ablation: v2-read over v1-code (reader v2 and payer resolver (prefixes, UPI ID)):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +0.0 points (+0.0 to +0.0)
- payment_exact_match: +0.0 points (+0.0 to +0.0)

Ablation: v2-read-automem over v2-read (identity memory learned from auto matches in the same run):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: -0.2 points (-0.3 to -0.0)
- payment_exact_match: -0.2 points (-0.3 to -0.0)

## hard: 20 ledgers, 6463 payments

| Metric | v1-code | v2-read | v2-read-automem |
|---|---|---|---|
| auto_precision | 98.5% (98.1% to 98.9%), 2827/2871 | 98.6% (98.3% to 98.9%), 3166/3211 | 98.6% (98.3% to 98.9%), 3166/3211 |
| wrong_confident_rate | 0.7% (0.5% to 0.9%), 44/6463 | 0.7% (0.5% to 0.8%), 45/6463 | 0.7% (0.5% to 0.8%), 45/6463 |
| auto_coverage | 44.4% (43.1% to 45.6%), 2871/6463 | 49.7% (48.5% to 50.7%), 3211/6463 | 49.7% (48.5% to 50.7%), 3211/6463 |
| payment_exact_match | 76.1% (75.2% to 77.0%), 4921/6463 | 78.8% (77.9% to 79.6%), 5095/6463 | 78.8% (77.9% to 79.6%), 5094/6463 |
| trap_handling | 100.0% (100.0% to 100.0%), 336/336 | 100.0% (100.0% to 100.0%), 336/336 | 100.0% (100.0% to 100.0%), 336/336 |
| review_recall_top3 | 80.7% (79.7% to 81.7%), 2459/3048 | 82.4% (81.2% to 83.4%), 2287/2776 | 82.3% (81.1% to 83.3%), 2285/2777 |

Ablation: v2-read over v1-code (reader v2 and payer resolver (prefixes, UPI ID)):
- auto_precision: +0.1 points (-0.1 to +0.3)
- auto_coverage: +5.3 points (+4.7 to +5.9)
- payment_exact_match: +2.7 points (+2.3 to +3.1)

Ablation: v2-read-automem over v2-read (identity memory learned from auto matches in the same run):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +0.0 points (+0.0 to +0.0)
- payment_exact_match: -0.0 points (-0.1 to +0.0)
