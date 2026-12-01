# Payment Matcher

## What it is
A demo tool for Indian B2B finance teams: it reads a bank statement (credits) and an open-invoice list, and works out which invoice(s) each payment settles. Code does all matching and checks every amount to the paisa; an optional AI step only picks between options the code already found.

## Who uses it
- A reviewer at a hiring company (Rentesy) judging a take-home: 2 to 5 minutes, first visit, wants to see it work and judge the thinking.
- An accounts-receivable person: knows NEFT/IMPS narrations, TDS deductions, short pays and lump sums; does not know this tool.

## The job
1. Choose data (sample or own two CSVs). 2. Match (seconds). 3. Check the payments the matcher is unsure about. 4. Download matches and unpaid invoices.

## Product truths (do not change)
- Statuses: auto (applied without a person), review (needs a person; up to 3 suggestions), unmatched (no invoice fits, or not an invoice payment).
- Nothing uncertain is applied silently. Decisions live in the browser tab until exported.
- Learned payer names are stored in this browser only. Samples are synthetic with an answer key.
- Accuracy page: held-out evaluation, rules baseline vs code pipeline vs AI step.

## Tone
Plain, specific, accountant-literate. Name the real cases (TDS, short pay, three invoices in one payment). No hype.
