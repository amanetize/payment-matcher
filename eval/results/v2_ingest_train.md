# Ingest evaluation, train ledgers

Run 2026-12-18T07:45:36+00:00. Code mapping only (no model).

| | Result |
|---|---|
| Statement files mapped with no person | 60/60 (100%) |
| ... with a balance column | 57/57 (100%) |
| ... without a balance column | 3/3 (100%) |
| Roles equal the truth | 60/60 (100%) |
| Credits equal the canonical file | 60/60 (100%) |
| Same statement as .xlsx, credits equal | 60/60 (100%) |
| Matching unchanged on ingested files | 60/60 (100%) |

Deliberately broken mappings: 145 tried, **0 wrong ones accepted**. Refused = not accepted without a person; corrected = accepted because code overrode the wrong part (for example an impossible date order) and read exactly the true credits.

- swap credit/debit: 47 tried, 47 refused, 0 corrected, 0 accepted wrong
- shift roles by one column: 60 tried, 60 refused, 0 corrected, 0 accepted wrong
- flip day and month: 25 tried, 0 refused, 25 corrected, 0 accepted wrong
- swap signed_amount/balance: 8 tried, 8 refused, 0 corrected, 0 accepted wrong
- swap amount_with_suffix/balance_with_suffix: 3 tried, 3 refused, 0 corrected, 0 accepted wrong
- swap amount/balance: 2 tried, 2 refused, 0 corrected, 0 accepted wrong

Per statement layout:

| Layout | Files | Mapped | Roles right | Credits right |
|---|---|---|---|---|
| L1 | 30 | 30 | 30 | 30 |
| L2 | 8 | 8 | 8 | 8 |
| L3 | 2 | 2 | 2 | 2 |
| L4 | 9 | 9 | 9 | 9 |
| L5 | 2 | 2 | 2 | 2 |
| L6 | 3 | 3 | 3 | 3 |
| L7 | 3 | 3 | 3 | 3 |
| L8 | 3 | 3 | 3 | 3 |

Invoice exports:

- canonical: 37/37 mapped, 37 rows right
- gst: 7/7 mapped, 7 rows right
- no_customer_id: 16/16 mapped, 16 rows right
