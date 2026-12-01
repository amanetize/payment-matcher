# Decision log (engine and eval)

Newest last. "Dev" means tuned on seeds 1 to 3 only.

## 2026-11-30

1. **Standard library only.** The engine must run inside a Vercel Python function. difflib does the fuzzy name matching; no rapidfuzz or pandas.
2. **Amounts are integer paise everywhere.** No float comparisons in matching.
3. **Package is relocatable.** `engine/` uses only relative imports, so it can be copied to `app/engine/` for the Vercel bundle.
4. **Deduction rates are a guess.** `engine/config.py` holds 0.1, 1, 2 and 10 percent, flagged `DEDUCTION_RATES_CONFIRMED = False`. The Income Tax Act 2025 renumbered TDS sections from April 2026, so confirm against https://www.incometaxindia.gov.in/w/tds-rates-1 before relying on them. The generator uses the same list, so changing it changes both sides.
5. **Ground truth convention for short pays.** Each invoice is allocated the cash actually received. With a deduction, that is invoice minus deduction (rounded to the rupee). With bank charges, the shortfall sits on the last invoice by date.
6. **Advance with no invoice has empty truth allocations** and expected status review. The matcher always shows an "advance" suggestion in the top 3 when it is plausible (dev).
7. **Auto matches consume balances, review items do not.** This is honest for a batch run (nobody has confirmed reviews yet), but stale invoices then cause later ambiguity. It costs coverage, not precision.
8. **Lump-sum solver pool is the 12 oldest open invoices of the customer**, subsets up to 6. Ranking among several exact solutions prefers older invoices, then fewer invoices.
9. **Abbreviated payer names** ("SHARMA E"): if the last token is a single letter, the initial must fit the customer name, otherwise the score is capped at 0.6. Stopped "SHARMA E" tying between Sharma Traders and Sharma Electricals (dev).
10. **Partial-payment candidates ranked most recent first** (dev). Oldest-first lost to stale invoices still waiting in review. Review recall top 3 on tier 3 dev went from 76 to 84 percent.
11. **Generator fix: identical-amount traps.** The twin invoice is kept open and the payment is dated after both invoices. Before this, some "traps" had only one open invoice and were not real traps.
12. **Same core name scores 0.88**, not 1.0 ("Patel Traders" vs "Patel Enterprises"), so an exact name beats a sibling business by the 0.10 margin needed for auto.

## Known failure modes (from the held-out run, not tuned on)

- Part payments and advances whose round amount happens to equal an exact subset of the customer's open invoices get auto-matched wrongly. This is the main source of wrong auto matches in tier 3.
- Lump sums and 1:1 payments go to review when stale invoices (settled by payments still in review) create a second exact solution.
- Part payments without a reference: the right invoice is often not in the top 3. Needs a person or stage 4.

## 2026-11-30: a confident payer limits stages 2 and 3 to that customer
Found in the app preview (tier 3 seed 4, P0001): with Iyer Pharma confident at 0.88, stage 3 still built hypotheses for
Sharma Traders (0.59, no open invoices), and its always-kept "advance" option took a top-3 slot. Now, once the payer is
confident, only that customer is searched. Checked on dev seeds 1 to 3 (all tiers): top-3 review recall 0.919 to 0.929,
auto precision and coverage unchanged. Limiting stage 3 alone gave 0.925. Held-out LLM runs before this change are void.

## 2026-11-30: deduction rates confirmed
Checked against incometaxindia.gov.in: the Income-tax Act 2025 (s.393) kept the 0.1, 1, 2 and 10 percent rates and only
renumbered the sections. `DEDUCTION_RATES_CONFIRMED` is now True and review reasons say "TDS". No change to the eval.
Known gap: real TDS is on the pre-GST value, which neither the engine nor the generator models yet.
