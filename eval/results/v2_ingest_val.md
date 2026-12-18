# Ingest evaluation, val ledgers

Run 2026-12-18T07:45:25+00:00. Code mapping only (no model).

| | Result |
|---|---|
| Statement files mapped with no person | 30/30 (100%) |
| ... with a balance column | 29/29 (100%) |
| ... without a balance column | 1/1 (100%) |
| Roles equal the truth | 30/30 (100%) |
| Credits equal the canonical file | 30/30 (100%) |
| Same statement as .xlsx, credits equal | 30/30 (100%) |
| Matching unchanged on ingested files | 30/30 (100%) |

Deliberately broken mappings: 72 tried, **0 wrong ones accepted**. Refused = not accepted without a person; corrected = accepted because code overrode the wrong part (for example an impossible date order) and read exactly the true credits.

- swap credit/debit: 22 tried, 22 refused, 0 corrected, 0 accepted wrong
- shift roles by one column: 30 tried, 30 refused, 0 corrected, 0 accepted wrong
- swap signed_amount/balance: 5 tried, 5 refused, 0 corrected, 0 accepted wrong
- flip day and month: 12 tried, 0 refused, 12 corrected, 0 accepted wrong
- swap amount/balance: 2 tried, 2 refused, 0 corrected, 0 accepted wrong
- swap amount_with_suffix/balance_with_suffix: 1 tried, 1 refused, 0 corrected, 0 accepted wrong

Per statement layout:

| Layout | Files | Mapped | Roles right | Credits right |
|---|---|---|---|---|
| L1 | 15 | 15 | 15 | 15 |
| L2 | 5 | 5 | 5 | 5 |
| L3 | 2 | 2 | 2 | 2 |
| L4 | 4 | 4 | 4 | 4 |
| L5 | 1 | 1 | 1 | 1 |
| L6 | 1 | 1 | 1 | 1 |
| L7 | 1 | 1 | 1 | 1 |
| L8 | 1 | 1 | 1 | 1 |

Invoice exports:

- canonical: 19/19 mapped, 19 rows right
- gst: 3/3 mapped, 3 rows right
- no_customer_id: 8/8 mapped, 8 rows right

Real family kaggle_indfor_2015_19 (train): mapped by T0, roles right True, running balance 1.0 on 116201 rows; broken mappings refused 2/2.
