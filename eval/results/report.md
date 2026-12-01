# Payment Matcher evaluation

Run: 2026-12-01T13:10:32+00:00. Code version: not under git.
Cells show the mean over seeds, with the min to max range in brackets.
Synthetic data designed by the author. Small N. Real bank data will behave differently.

## Held-out test seeds: 4, 5, 6, 7, 8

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
| Auto coverage | 64.8% (60.8 to 68.6) | 90.4% (88.5 to 93.8) |
| Payment exact match | 69.8% (66.2 to 74.0) | 98.9% (97.6 to 100.0) |
| Allocation F1 | 57.8% (51.6 to 62.0) | 98.9% (97.6 to 100.0) |
| Trap handling (sent to review) | n/a | n/a |
| Review recall, top 3 | n/a | 97.5% (87.5 to 100.0) |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 1.9% (0.6 to 3.6) |

### Tier 3 (1639 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 97.9% (97.0 to 98.5) | 97.8% (96.4 to 99.4) |
| Wrong-confident rate | 0.9% (0.6 to 1.2) | 1.2% (0.3 to 1.8) |
| Auto coverage | 39.8% (38.5 to 41.5) | 53.6% (50.8 to 56.3) |
| Payment exact match | 46.2% (45.2 to 47.1) | 80.8% (76.9 to 84.3) |
| Allocation F1 | 44.8% (43.3 to 46.1) | 85.0% (81.4 to 87.7) |
| Trap handling (sent to review) | 0.0% | 100.0% |
| Review recall, top 3 | n/a | 85.3% (82.4 to 88.1) |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 15.0% (13.1 to 16.8) |

## Dev seeds (used for tuning, do not report): 1, 2, 3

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
| Auto coverage | 63.8% (61.1 to 65.2) | 87.0% (82.9 to 90.5) |
| Payment exact match | 71.2% (70.3 to 72.0) | 98.4% (97.7 to 99.4) |
| Allocation F1 | 59.3% (59.1 to 59.7) | 98.7% (98.0 to 99.2) |
| Trap handling (sent to review) | n/a | n/a |
| Review recall, top 3 | n/a | 100.0% |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 3.1% (1.8 to 5.1) |

### Tier 3 (971 payments)

| Metric | B0 | Final (stages 0 to 3) |
|---|---|---|
| Auto-tier precision (headline) | 99.8% (99.3 to 100.0) | 99.0% (98.2 to 99.5) |
| Wrong-confident rate | 0.1% (0.0 to 0.3) | 0.5% (0.3 to 1.0) |
| Auto coverage | 40.5% (38.4 to 44.3) | 54.5% (52.6 to 56.6) |
| Payment exact match | 48.2% (45.3 to 51.0) | 82.3% (80.9 to 84.8) |
| Allocation F1 | 46.0% (42.4 to 50.6) | 85.9% (84.4 to 88.2) |
| Trap handling (sent to review) | 0.0% | 100.0% |
| Review recall, top 3 | n/a | 85.7% (82.4 to 91.7) |
| Non-invoice credits left unmatched | 100.0% | 100.0% |
| Projected LLM call rate | 0.0% | 16.4% (14.1 to 19.8) |

## Error analysis

### B0, dev seeds: top failure categories

- **missed auto (unmatched): lump**: 301
  - tier 1 seed 1 P0048: `NEFT-ICICN30862085080799-MEHTA TEXTILES-GOODS-XXXXXX1984` 86,880.00. Truth: INV-1015 18,880.00, INV-1050 22,000.00, INV-1057 20,000.00, INV-1068 26,000.00 (no note). Predicted: none.
  - tier 1 seed 1 P0056: `NEFT-HDFCN46643289302320-PATEL ENTERPRISES-SETTLEMENT-XXXXXX7924` 67,000.00. Truth: INV-1056 44,000.00, INV-1072 23,000.00 (no note). Predicted: none.
- **unmatched, should be review: partial**: 106
  - tier 3 seed 1 P0017: `NEFT-PUNBN45063290383931-PILLAI M-PAYMENT-XXXXXX3352` 35,500.00. Truth: INV-1043 35,500.00 (part payment). Predicted: none.
  - tier 3 seed 1 P0042: `RTGS/ICICR277107234967173/SHARMA TRADERS/PAYMENT` 4,500.00. Truth: INV-1030 4,500.00 (part payment). Predicted: none.
- **unmatched, should be review: short_pay**: 97
  - tier 2 seed 1 P0032: `UPI/826534461994/MEHTA TEXTILES/mehtatexti@paytm/SUPPLY` 29,400.00. Truth: INV-1058 7,840.00, INV-1066 21,560.00 (deduction 2%). Predicted: none.
  - tier 2 seed 1 P0054: `UPI/984810015964/SHARM TRADERS/sharmtrade@ybl/GOODS` 93,060.00. Truth: INV-1092 93,060.00 (deduction 1%). Predicted: none.
- **unmatched, should be review: payer_differs**: 81
  - tier 3 seed 1 P0013: `UPI/124612276483/PATEL AGENCIES/patelagenc@okhdfcbank/ACCOUNT` 11,210.00. Truth: INV-1020 11,210.00 (payer is not the customer name). Predicted: none.
  - tier 3 seed 1 P0021: `IMPS/P2A/997785709497/ARUP DAS/ACCOUNT` 18,000.00. Truth: INV-1063 18,000.00 (payer is not the customer name). Predicted: none.
- **unmatched, should be review: trap**: 43
  - tier 3 seed 1 P0026: `UPI/333187438515/KHAN G/khang@paytm/MATERIAL` 13,334.00. Truth: INV-1052 13,334.00 (identical amount open on INV-1052 and INV-1075). Predicted: none.
  - tier 3 seed 1 P0035: `NEFT-UTIBN34001682987379-DESAI C-SETTLEMENT-XXXXXX3675` 16,756.00. Truth: INV-1058 16,756.00 (identical amount open on INV-1058 and INV-1078). Predicted: none.
- **unmatched, should be review: advance**: 41
  - tier 3 seed 1 P0001: `NEFT-HDFCN31132842104997-REDDY AGRO F-MATERIAL-XXXXXX4642` 16,000.00. Truth: INV-1003 8,000.00 (overpayment, 8000 rupees unapplied). Predicted: none.
  - tier 3 seed 1 P0009: `NEFT-KKBKN11492969541339-SINGH AUTO PARTS-DUES-XXXXXX4698` 41,158.00. Truth: INV-1018 33,158.00 (overpayment, 8000 rupees unapplied). Predicted: none.

### Final (stages 0 to 3), dev seeds: top failure categories

- **review without right answer in top 3: partial**: 35
  - tier 3 seed 1 P0079: `UPI/703124648639/BANERJEE BOOKS LLP/banerjeebo@paytm/SETTLEMENT` 43,000.00. Truth: INV-1121 43,000.00 (part payment). Predicted: INV-1036 19,000.00, INV-1165 19,000.00.
  - tier 3 seed 1 P0087: `UPI/551658206569/JOSHI P/joship@ybl/DUES` 12,000.00. Truth: INV-1127 12,000.00 (part payment). Predicted: INV-1208 12,000.00.
- **missed auto (review): lump**: 34
  - tier 2 seed 1 P0040: `UPI/196253854756/DAS PRINTERS/dasprinter@oksbi/GOODS` 63,444.00. Truth: INV-1006 29,000.00, INV-1031 4,000.00, INV-1038 30,444.00 (no note). Predicted: INV-1006 29,000.00, INV-1031 4,000.00, INV-1038 30,444.00.
  - tier 2 seed 1 P0053: `UPI/747524506278/SHARMA TRADERS LLP/sharmatrad@okhdfcbank/DUES` 54,000.00. Truth: INV-1087 22,000.00, INV-1112 32,000.00 (no note). Predicted: INV-1087 22,000.00, INV-1112 32,000.00.
- **missed auto (review): noref_1to1**: 16
  - tier 2 seed 1 P0058: `IMPS/P2A/346880553740/SINGH AUTO PARTS PVT L/DUES` 26,786.00. Truth: INV-1060 26,786.00 (no note). Predicted: INV-1060 26,786.00.
  - tier 2 seed 1 P0122: `UPI/812292074007/DAS P/dasp@ybl/SETTLEMENT` 4,000.00. Truth: INV-1208 4,000.00 (no note). Predicted: INV-1031 4,000.00.
- **review without right answer in top 3: payer_differs**: 9
  - tier 3 seed 1 P0165: `UPI/922353567893/KIRAN MEHTA/kiranmehta@paytm/ACCOUNT` 60,534.00. Truth: INV-1315 60,534.00 (payer is not the customer name). Predicted: INV-1195 60,534.00.
  - tier 3 seed 1 P0258: `UPI/532103413948/SUNITA SHARMA/sunitashar@paytm/SUPPLY` 24,898.00. Truth: INV-1406 24,898.00 (payer is not the customer name). Predicted: INV-1411 24,898.00.
- **wrong auto: advance**: 3
  - tier 3 seed 1 P0097: `NEFT-SBINN43164565955384-MS REDDY AGRO FOODS-SETTLEMENT-XXXXXX7678` 20,000.00. Truth: INV-1178 12,000.00 (overpayment, 8000 rupees unapplied). Predicted: INV-1003 8,000.00, INV-1178 12,000.00.
  - tier 3 seed 1 P0269: `IMPS/P2A/101494138258/VERMAHARDWARE/SUPPLY` 145,000.00. Truth: INV-1477 137,000.00 (overpayment, 8000 rupees unapplied). Predicted: INV-1393 8,000.00, INV-1477 137,000.00.
- **review without right answer in top 3: short_pay**: 2
  - tier 3 seed 1 P0038: `IMPS/P2A/497065899577/VERMA HARDWARE PVT LTD/MATERIAL` 49,510.00. Truth: INV-1104 28,527.00, INV-1115 20,983.00 (deduction 0.1%). Predicted: INV-1104 28,556.00, INV-1115 20,954.00.
  - tier 3 seed 2 P0176: `UPI/564256734498/MS MENON LOGISTICS/msmenonlog@oksbi/DUES` 30,768.00. Truth: INV-1126 15,443.00, INV-1242 15,325.00 (deduction 0.1%). Predicted: INV-1126 15,458.00, INV-1242 15,310.00.

### B0, test seeds: top failure categories

- **missed auto (unmatched): lump**: 493
  - tier 1 seed 4 P0072: `UPI/906009960032/PATEL E/patele@paytm/MATERIAL` 118,354.00. Truth: INV-1035 22,302.00, INV-1054 23,246.00, INV-1055 22,774.00, INV-1085 50,032.00 (no note). Predicted: none.
  - tier 1 seed 4 P0081: `NEFT-YESBN92659631183950-SHARMA E-MATERIAL-XXXXXX3555` 52,038.00. Truth: INV-1058 16,638.00, INV-1074 35,400.00 (no note). Predicted: none.
- **unmatched, should be review: partial**: 208
  - tier 3 seed 4 P0001: `NEFT-SBINN96519941322163-IYER PHARMA PVT LTD-ACCOUNT-XXXXXX7892` 6,500.00. Truth: INV-1002 6,500.00 (part payment). Predicted: none.
  - tier 3 seed 4 P0010: `IMPS/P2A/268125024020/JOSHI P/PAYMENT` 3,500.00. Truth: INV-1016 3,500.00 (part payment). Predicted: none.
- **unmatched, should be review: short_pay**: 180
  - tier 2 seed 4 P0023: `UPI/814015589441/VERMA HARDWARE PVT LTD/vermahardw@paytm/SETTLEMENT` 18,616.46. Truth: INV-1041 18,616.46 (bank charges). Predicted: none.
  - tier 2 seed 4 P0025: `NEFT-UTIBN30721327082641-SINGH AUTO PARTS-MATERIAL-XXXXXX6738` 18,631.82. Truth: INV-1005 6,254.00, INV-1022 12,377.82 (bank charges). Predicted: none.
- **unmatched, should be review: payer_differs**: 119
  - tier 3 seed 4 P0013: `IMPS/P2A/593332044732/SURESH PILLAI/SUPPLY` 20,000.00. Truth: INV-1050 20,000.00 (payer is not the customer name). Predicted: none.
  - tier 3 seed 4 P0016: `UPI/377866312166/KHAN FASHIONS/khanfashio@oksbi/ACCOUNT` 42,000.00. Truth: INV-1051 42,000.00 (payer is not the customer name). Predicted: none.
- **unmatched, should be review: trap**: 85
  - tier 3 seed 4 P0031: `UPI/676185064851/DAS PRINTERS LLP/dasprinter@ybl/SUPPLY` 64,074.00. Truth: INV-1031 64,074.00 (identical amount open on INV-1031 and INV-1094). Predicted: none.
  - tier 3 seed 4 P0077: `RTGS/UTIBR948605010856083/MS DAS PRINTERS/PAYMENT` 58,292.00. Truth: INV-1074 58,292.00 (identical amount open on INV-1026 and INV-1074). Predicted: none.
- **unmatched, should be review: advance**: 58
  - tier 3 seed 4 P0046: `UPI/237183223969/MS REDDY AGRO FOODS/msreddyagr@oksbi/GOODS` 50,000.00. Truth: none (advance, no invoice yet). Predicted: none.
  - tier 3 seed 4 P0090: `IMPS/P2A/334763278671/PATEL RTADERS/DUES` 40,000.00. Truth: none (advance, no invoice yet). Predicted: none.

### Final (stages 0 to 3), test seeds: top failure categories

- **review without right answer in top 3: partial**: 78
  - tier 3 seed 4 P0049: `NEFT-ICICN11113621272168-SINGH AUTO PATRS-ACCOUNT-XXXXXX9649` 2,500.00. Truth: INV-1105 2,500.00 (part payment). Predicted: INV-1124 2,500.00.
  - tier 3 seed 4 P0087: `NEFT-HDFCN58974471391450-SAXENA PLASTICS LLP-SETTLEMENT-XXXXXX9294` 5,160.00. Truth: INV-1056 5,160.00 (final instalment). Predicted: INV-1186 5,160.00.
- **missed auto (review): lump**: 44
  - tier 1 seed 8 P0104: `UPI/683201965261/MEHTA T/mehtat@ybl/PAYMENT` 85,782.00. Truth: INV-1088 40,828.00, INV-1094 5,000.00, INV-1099 9,000.00, INV-1102 7,000.00, INV-1121 23,954.00 (no note). Predicted: INV-1088 40,828.00, INV-1094 5,000.00, INV-1099 9,000.00, INV-1102 7,000.00, INV-1121 23,954.00.
  - tier 2 seed 4 P0033: `NEFT-HDFCN28806966334675-BOSE ELECTRNOICS-SETTLEMENT-XXXXXX1918` 47,116.00. Truth: INV-1081 19,000.00, INV-1086 9,000.00, INV-1093 13,570.00, INV-1100 5,546.00 (no note). Predicted: INV-1071 9,000.00, INV-1081 19,000.00, INV-1093 13,570.00, INV-1100 5,546.00.
- **missed auto (review): noref_1to1**: 23
  - tier 1 seed 4 P0011: `RTGS/PUNBR404414486824267/REDDY AGRO FOODS PVT L/GOODS` 7,000.00. Truth: INV-1011 7,000.00 (no note). Predicted: INV-1011 7,000.00.
  - tier 1 seed 4 P0064: `NEFT-HDFCN15990998317077-MS REDDY AGRO FOODS-ACCOUNT-XXXXXX9153` 25,000.00. Truth: INV-1068 25,000.00 (no note). Predicted: INV-1068 25,000.00.
- **wrong auto: lump**: 8
  - tier 2 seed 5 P0102: `UPI/957588576797/SHARMA ELECTRICALS/sharmaelec@ybl/ACCOUNT` 52,000.00. Truth: INV-1122 30,000.00, INV-1140 18,000.00, INV-1161 4,000.00 (no note). Predicted: INV-1201 52,000.00.
  - tier 2 seed 5 P0118: `IMPS/P2A/853679840256/SHARMA ELECTRICALS/MATERIAL` 139,814.00. Truth: INV-1187 32,000.00, INV-1193 45,784.00, INV-1201 52,000.00, INV-1216 10,030.00 (no note). Predicted: INV-1122 30,000.00, INV-1140 18,000.00, INV-1161 4,000.00, INV-1187 32,000.00, INV-1193 45,784.00, INV-1216 10,030.00.
- **wrong auto: partial**: 8
  - tier 3 seed 4 P0200: `UPI/193541111117/KAPOOR F/kapoorf@oksbi/DUES` 13,000.00. Truth: INV-1336 13,000.00 (part payment). Predicted: INV-1211 13,000.00.
  - tier 3 seed 4 P0319: `UPI/649578685685/KAPOOR F/kapoorf@okhdfcbank/BILLS` 11,000.00. Truth: INV-1336 11,000.00 (final instalment). Predicted: INV-1130 11,000.00.
- **review without right answer in top 3: payer_differs**: 7
  - tier 3 seed 4 P0016: `UPI/377866312166/KHAN FASHIONS/khanfashio@oksbi/ACCOUNT` 42,000.00. Truth: INV-1051 42,000.00 (payer is not the customer name). Predicted: INV-1055 41,000.00.
  - tier 3 seed 5 P0236: `UPI/920528201210/MENON CARGO/menoncargo@okhdfcbank/DUES` 25,000.00. Truth: INV-1417 25,000.00 (payer is not the customer name). Predicted: INV-1071 25,000.00.
