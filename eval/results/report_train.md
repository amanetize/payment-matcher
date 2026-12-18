# Payment Matcher evaluation

Run: 2026-12-17T13:22:24+00:00. Code version: d40ae99.
Cells show the mean over seeds, with the min to max range in brackets.
Synthetic data designed by the author. Small N. Real bank data will behave differently.

## Train seeds (used for tuning, do not report): 1, 2, 3

### Tier 1 (325 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 100.0% | 100.0% |
| Wrong-confident rate | 0.0% | 0.0% |
| Auto coverage | 89.8% (85.8 to 92.7) | 94.1% (92.5 to 95.4) |
| Payment exact match | 95.7% (93.4 to 97.2) | 100.0% |
| Allocation F1 | 93.3% (90.0 to 95.1) | 100.0% |
| Trap handling (sent to review) | n/a | n/a |
| Review recall, top 3 | n/a | n/a |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 0.0% |

### Tier 2 (507 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 100.0% | 100.0% |
| Wrong-confident rate | 0.0% | 0.0% |
| Auto coverage | 62.4% (59.4 to 64.0) | 85.0% (82.3 to 88.1) |
| Payment exact match | 69.8% (68.6 to 70.7) | 98.2% (97.7 to 98.8) |
| Allocation F1 | 58.4% (57.9 to 59.0) | 98.4% (98.0 to 98.8) |
| Trap handling (sent to review) | n/a | n/a |
| Review recall, top 3 | n/a | 100.0% |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 5.1% (4.8 to 5.7) |

### Tier 3 (971 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 99.8% (99.3 to 100.0) | 99.0% (98.2 to 99.5) |
| Wrong-confident rate | 0.1% (0.0 to 0.3) | 0.5% (0.3 to 1.0) |
| Auto coverage | 39.2% (37.1 to 42.5) | 52.8% (51.1 to 54.3) |
| Payment exact match | 47.0% (44.0 to 49.3) | 81.8% (80.8 to 83.6) |
| Allocation F1 | 44.9% (41.3 to 49.1) | 85.3% (84.2 to 86.6) |
| Trap handling (sent to review) | 0.0% | 100.0% |
| Review recall, top 3 | n/a | 86.0% (82.6 to 91.9) |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 18.7% (16.9 to 22.0) |

## Error analysis

### B0, train seeds: top failure categories

- **missed auto (unmatched): lump**: 301
  - tier 1 seed 1 P0048: `NEFT-ICICN30862085080-MEHTA TEXTILES-GOODS-XXXXXX1984` 86,880.00. Truth: INV-1015 18,880.00, INV-1050 22,000.00, INV-1057 20,000.00, INV-1068 26,000.00 (no note). Predicted: none.
  - tier 1 seed 1 P0056: `NEFT-HDFCN46643289302-PATEL ENTERPRISES-SETTLEMENT-XXXXXX7924` 67,000.00. Truth: INV-1056 44,000.00, INV-1072 23,000.00 (no note). Predicted: none.
- **unmatched, should be review: partial**: 106
  - tier 3 seed 1 P0017: `NEFT-PUNBN45063290383-PILLAI M` 35,500.00. Truth: INV-1043 35,500.00 (part payment). Predicted: none.
  - tier 3 seed 1 P0042: `RTGS/ICICR27710723496/SHARMA TRADERS/PAYMENT` 4,500.00. Truth: INV-1030 4,500.00 (part payment). Predicted: none.
- **unmatched, should be review: short_pay**: 97
  - tier 2 seed 1 P0032: `UPI/826534461994/MEHTA TEXTILES/mehtatexti@paytm/SUPPLY` 29,400.00. Truth: INV-1058 7,840.00, INV-1066 21,560.00 (deduction 2%). Predicted: none.
  - tier 2 seed 1 P0054: `UPI/984810015964/SHARM TRADERS/sharmtrade@ybl/GOODS` 93,060.00. Truth: INV-1092 93,060.00 (deduction 1%). Predicted: none.
- **unmatched, should be review: payer_differs**: 79
  - tier 3 seed 1 P0013: `UPI/124612276483/PATEL AGE` 11,210.00. Truth: INV-1020 11,210.00 (payer is not the customer name). Predicted: none.
  - tier 3 seed 1 P0021: `IMPS/P2A/997785709497/ARU` 18,000.00. Truth: INV-1063 18,000.00 (payer is not the customer name). Predicted: none.
- **unmatched, should be review: trap**: 43
  - tier 3 seed 1 P0026: `UPI/333187438515/KHAN G/khan` 13,334.00. Truth: INV-1052 13,334.00 (identical amount open on INV-1052 and INV-1075). Predicted: none.
  - tier 3 seed 1 P0035: `NEFT-UTIBN34001682987-DESAI` 16,756.00. Truth: INV-1058 16,756.00 (identical amount open on INV-1058 and INV-1078). Predicted: none.
- **unmatched, should be review: advance**: 41
  - tier 3 seed 1 P0001: `NEFT-HDFCN31132842104-REDDY AGRO F-MATERIAL-XXXXXX4642` 16,000.00. Truth: INV-1003 8,000.00 (overpayment, 8000 rupees unapplied). Predicted: none.
  - tier 3 seed 1 P0009: `NEFT-KKBKN11492969541-SING` 41,158.00. Truth: INV-1018 33,158.00 (overpayment, 8000 rupees unapplied). Predicted: none.

### Final (stages 0 to 3), train seeds: top failure categories

- **missed auto (review): lump**: 41
  - tier 2 seed 1 P0040: `UPI/196253854756/DAS PRINTER` 63,444.00. Truth: INV-1006 29,000.00, INV-1031 4,000.00, INV-1038 30,444.00 (no note). Predicted: INV-1006 29,000.00, INV-1031 4,000.00, INV-1038 30,444.00.
  - tier 2 seed 1 P0053: `UPI/747524506278/SHARMA TRADERS LLP/sharmatrad@okhdfcbank/DUES` 54,000.00. Truth: INV-1087 22,000.00, INV-1112 32,000.00 (no note). Predicted: INV-1087 22,000.00, INV-1112 32,000.00.
- **review without right answer in top 3: partial**: 36
  - tier 3 seed 1 P0079: `UPI/703124648639/BANERJEE BOOKS LLP/banerjeebo@paytm/SETTLEMENT` 43,000.00. Truth: INV-1121 43,000.00 (part payment). Predicted: INV-1036 19,000.00, INV-1165 19,000.00.
  - tier 3 seed 1 P0087: `UPI/551658206569/JOSHI P/joship@ybl/DUES` 12,000.00. Truth: INV-1127 12,000.00 (part payment). Predicted: INV-1208 12,000.00.
- **missed auto (review): noref_1to1**: 26
  - tier 2 seed 1 P0058: `IMPS/P2A/346880553740/SINGH AUTO PARTS PVT L/DUES` 26,786.00. Truth: INV-1060 26,786.00 (no note). Predicted: INV-1060 26,786.00.
  - tier 2 seed 1 P0122: `UPI/812292074007/DAS P/dasp@ybl` 4,000.00. Truth: INV-1208 4,000.00 (no note). Predicted: INV-1031 4,000.00.
- **missed auto (review): ref_1to1**: 10
  - tier 2 seed 2 P0137: `NEFT-UTIBN38219232955-MS` 29,264.00. Truth: INV-1285 29,264.00 (no note). Predicted: INV-1285 29,264.00.
  - tier 2 seed 3 P0145: `NEFT-HDFCN32025223295-NIAR S` 7,434.00. Truth: INV-1281 7,434.00 (no note). Predicted: INV-1281 7,434.00.
- **review without right answer in top 3: payer_differs**: 9
  - tier 3 seed 1 P0163: `NEFT-YESBN43637542671-SOURAV BAN` 20,000.00. Truth: INV-1201 20,000.00 (payer is not the customer name). Predicted: INV-1042 20,000.00.
  - tier 3 seed 1 P0165: `UPI/922353567893/KIRAN MEHTA/kiranmehta@paytm/ACCOUNT` 60,534.00. Truth: INV-1315 60,534.00 (payer is not the customer name). Predicted: INV-1195 60,534.00.
- **missed auto (unmatched): lump**: 4
  - tier 2 seed 3 P0042: `NEFT-PUNBN21795179738-MS I` 127,086.00. Truth: INV-1012 10,148.00, INV-1024 79,768.00, INV-1025 13,570.00, INV-1036 9,440.00, INV-1051 14,160.00 (no note). Predicted: none.
  - tier 3 seed 1 P0307: `UPI/130801430672/BOSEELECTRONICS/boseelectr@okhdfcbank/ACCOUNT` 97,116.00. Truth: INV-1405 41,536.00, INV-1417 8,000.00, INV-1464 11,000.00, INV-1500 36,580.00 (no note). Predicted: none.
