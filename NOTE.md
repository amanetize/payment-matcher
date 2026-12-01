# Payment Matcher: submission note

**Live:** https://payment-matcher-six.vercel.app/

**What it does.** Bank payments often arrive with no invoice reference, and someone has to work out which payment covers which invoice(s). Payment Matcher takes invoices and a bank statement as CSVs and proposes, for each payment, the invoice set, the amounts and a one-line reason. Confident matches are marked auto. Lump sums, short pays, part payments, advances and look-alike amounts go to a review queue with three ranked suggestions.

**How it works.** Code does everything checkable: name matching, subset-sum search for lump sums, and short-pay and part-payment hypotheses. A model (gpt-oss-20b on Groq) is called only on about 15% of payments, to resolve a messy payer name or break a tie. It picks among options the code built and never invents amounts; every match is re-checked in code.

**How I evaluated it.** Synthetic ledgers with known answers, three difficulty tiers, 8 seeds: 3 for tuning, 5 held out and reported. Headline metric is precision of auto matches, because a confident wrong match costs more than one sent to review.

On the hardest tier (1,639 held-out payments):

| | Rules only | Code stages | Code + model |
|---|---|---|---|
| Auto-match precision | 97.9% | 97.8% | **98.4%** |
| Auto coverage | 39.8% | 53.6% | **60.3%** |
| Payments fully right | 46.2% | 80.8% | **81.8%** |
| Look-alike traps sent to review | 0% | 100% | 100% |

242 model calls, 0 failures, 0.46 s median, $0. The larger gpt-oss-120b matched it on the seed it ran on.

A single-LLM-prompt baseline could not run: each prompt must carry the whole open-invoice book (8 to 10K tokens), over the provider's limit, and it grows with the ledger. Stage 4 sends only code-built candidates, about 550 tokens a call.

**What a reviewer can see live.** Each AI decision is shown with the model's reasoning next to the code's options. Accepting a suggestion for an unclear payer teaches the matcher that payer name; the next run auto-matches more, still only when amounts add up exactly (held-out test: Hard-tier coverage 51.8% to 53.5%, wrong autos 12 to 10). All numbers, failure cases and method are on https://payment-matcher-six.vercel.app/eval.

**Limits.** Synthetic data I designed; real statements will differ. TDS rates match s.393 of the Income-tax Act 2025, but TDS on the pre-GST amount (2% on an 18% GST invoice is about 1.7% of the total) is not modelled yet. No bank or accounting connection, no login.

**With a real customer.** Run it in shadow mode on a redacted ledger, measure auto precision on their data, and only then let it auto-confirm.
