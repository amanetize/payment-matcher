# v2 evaluation, val ledgers

Run 2026-12-18T08:16:57+00:00. Synthetic ledgers from generator v2. Intervals: 95%, bootstrap over ledgers, not payments. Counts beside each value.

## easy: 10 ledgers, 1122 payments

| Metric | v1-rules | v1-code | v2-read | v2-scored |
|---|---|---|---|---|
| auto_precision | 100.0% (100.0% to 100.0%), 1001/1001 | 100.0% (100.0% to 100.0%), 1035/1035 | 100.0% (100.0% to 100.0%), 1035/1035 | 100.0% (100.0% to 100.0%), 1050/1050 |
| wrong_confident_rate | 0.0% (0.0% to 0.0%), 0/1122 | 0.0% (0.0% to 0.0%), 0/1122 | 0.0% (0.0% to 0.0%), 0/1122 | 0.0% (0.0% to 0.0%), 0/1122 |
| auto_coverage | 89.2% (86.4% to 91.8%), 1001/1122 | 92.2% (89.7% to 94.4%), 1035/1122 | 92.2% (89.7% to 94.4%), 1035/1122 | 93.6% (91.1% to 95.8%), 1050/1122 |
| payment_exact_match | 95.2% (94.0% to 96.2%), 1068/1122 | 99.9% (99.7% to 100.0%), 1121/1122 | 99.9% (99.7% to 100.0%), 1121/1122 | 100.0% (100.0% to 100.0%), 1122/1122 |
| trap_handling | n/a | n/a | n/a | n/a |
| review_recall_top3 | n/a | 100.0% (100.0% to 100.0%), 20/20 | 100.0% (100.0% to 100.0%), 20/20 | 100.0% (100.0% to 100.0%), 5/5 |

Ablation: v1-code over v1-rules (stages 2 and 3: lump-sum search and short-pay hypotheses):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +3.0 points (+2.3 to +4.0)
- payment_exact_match: +4.7 points (+3.8 to +5.8)

Ablation: v2-read over v1-code (reader v2 and payer resolver (prefixes, UPI ID)):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +0.0 points (+0.0 to +0.0)
- payment_exact_match: +0.0 points (+0.0 to +0.0)

Ablation: v2-scored over v2-read (learned scorer with calibrated probability and threshold, replacing v1's routing rules):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +1.3 points (+0.4 to +2.2)
- payment_exact_match: +0.1 points (+0.0 to +0.3)

## medium: 10 ledgers, 1647 payments

| Metric | v1-rules | v1-code | v2-read | v2-scored |
|---|---|---|---|---|
| auto_precision | 100.0% (100.0% to 100.0%), 976/976 | 100.0% (100.0% to 100.0%), 1317/1317 | 100.0% (100.0% to 100.0%), 1317/1317 | 100.0% (100.0% to 100.0%), 1403/1403 |
| wrong_confident_rate | 0.0% (0.0% to 0.0%), 0/1647 | 0.0% (0.0% to 0.0%), 0/1647 | 0.0% (0.0% to 0.0%), 0/1647 | 0.0% (0.0% to 0.0%), 0/1647 |
| auto_coverage | 59.3% (57.4% to 61.1%), 976/1647 | 80.0% (78.5% to 81.4%), 1317/1647 | 80.0% (78.5% to 81.4%), 1317/1647 | 85.2% (83.6% to 86.6%), 1403/1647 |
| payment_exact_match | 65.8% (63.7% to 67.8%), 1084/1647 | 97.8% (97.0% to 98.5%), 1611/1647 | 97.8% (97.0% to 98.5%), 1611/1647 | 98.3% (97.5% to 99.0%), 1619/1647 |
| trap_handling | n/a | n/a | n/a | n/a |
| review_recall_top3 | n/a | 97.3% (95.0% to 99.5%), 215/221 | 97.3% (95.0% to 99.5%), 215/221 | 95.6% (91.8% to 99.1%), 129/135 |

Ablation: v1-code over v1-rules (stages 2 and 3: lump-sum search and short-pay hypotheses):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +20.7 points (+19.1 to +22.6)
- payment_exact_match: +32.0 points (+30.1 to +34.2)

Ablation: v2-read over v1-code (reader v2 and payer resolver (prefixes, UPI ID)):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +0.0 points (+0.0 to +0.0)
- payment_exact_match: +0.0 points (+0.0 to +0.0)

Ablation: v2-scored over v2-read (learned scorer with calibrated probability and threshold, replacing v1's routing rules):
- auto_precision: +0.0 points (+0.0 to +0.0)
- auto_coverage: +5.2 points (+4.1 to +6.5)
- payment_exact_match: +0.5 points (+0.1 to +0.9)

## hard: 10 ledgers, 3162 payments

| Metric | v1-rules | v1-code | v2-read | v2-scored |
|---|---|---|---|---|
| auto_precision | 99.1% (98.5% to 99.6%), 1112/1122 | 98.6% (98.1% to 99.0%), 1445/1466 | 99.0% (98.5% to 99.5%), 1612/1629 | 99.2% (98.7% to 99.7%), 1741/1755 |
| wrong_confident_rate | 0.3% (0.1% to 0.5%), 10/3162 | 0.7% (0.4% to 0.9%), 21/3162 | 0.5% (0.3% to 0.8%), 17/3162 | 0.4% (0.2% to 0.7%), 14/3162 |
| auto_coverage | 35.5% (34.6% to 36.5%), 1122/3162 | 46.4% (45.1% to 47.5%), 1466/3162 | 51.5% (49.9% to 52.7%), 1629/3162 | 55.5% (54.1% to 56.7%), 1755/3162 |
| payment_exact_match | 42.4% (41.9% to 43.0%), 1342/3162 | 78.4% (77.0% to 79.7%), 2479/3162 | 81.2% (80.0% to 82.3%), 2566/3162 | 84.3% (83.3% to 85.3%), 2666/3162 |
| trap_handling | 0.0% (0.0% to 0.0%), 0/173 | 98.8% (97.0% to 100.0%), 171/173 | 99.4% (98.2% to 100.0%), 172/173 | 99.4% (98.2% to 100.0%), 172/173 |
| review_recall_top3 | n/a | 82.8% (80.2% to 85.4%), 1195/1444 | 84.5% (82.0% to 86.9%), 1121/1327 | 84.1% (81.4% to 86.7%), 1010/1201 |

Ablation: v1-code over v1-rules (stages 2 and 3: lump-sum search and short-pay hypotheses):
- auto_precision: -0.5 points (-0.9 to -0.2)
- auto_coverage: +10.9 points (+10.2 to +11.4)
- payment_exact_match: +36.0 points (+34.8 to +37.2)

Ablation: v2-read over v1-code (reader v2 and payer resolver (prefixes, UPI ID)):
- auto_precision: +0.4 points (+0.2 to +0.7)
- auto_coverage: +5.2 points (+4.3 to +6.0)
- payment_exact_match: +2.8 points (+2.0 to +3.5)

Ablation: v2-scored over v2-read (learned scorer with calibrated probability and threshold, replacing v1's routing rules):
- auto_precision: +0.2 points (-0.0 to +0.6)
- auto_coverage: +4.0 points (+3.4 to +4.5)
- payment_exact_match: +3.2 points (+2.3 to +4.0)
