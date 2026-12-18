# Payment Matcher: submission note

**Live:** https://payment-matcher-six.vercel.app/

**What it does.** Bank payments often arrive with no invoice reference, and someone has to work out which payment covers which invoice(s). Payment Matcher takes invoices and a bank statement as CSVs and proposes, for each payment, the invoice set, the amounts and a one-line reason. Confident matches are marked auto. Lump sums, short pays, part payments, advances and look-alike amounts go to a review queue with three ranked suggestions.

**How it works.** Code does everything checkable: name matching, subset-sum search for lump sums, and short-pay and part-payment hypotheses. A model (gpt-oss-20b on Groq) is called only on under a fifth of payments, to resolve a messy payer name or break a tie. It picks among options the code built and never invents amounts; every match is re-checked in code.

**How I evaluated it.** Synthetic ledgers with known answers, three difficulty tiers, fixed splits: train seeds 1 to 3 (tuned on), val seeds 4 to 8 (reported below), test seeds 9 to 13 (never generated, kept for one final run). Seeds 4 to 8 were called held-out until 17 Dec 2026; their results had been read by then, so they are val now. Since then the synthetic narrations also copy three details of real bank statements (16-character references, bank-style cash and card lines, narrations cut off at 25 to 35 characters), which made the data harder. Headline metric is precision of auto matches, because a confident wrong match costs more than one sent to review.

On the hardest tier (1,639 val payments):

| | Rules only | Code stages |
|---|---|---|
| Auto-match precision | 97.8% | 97.8% |
| Auto coverage | 38.1% | **51.2%** |
| Payments fully right | 44.4% | **79.6%** |
| Look-alike traps sent to review | 0% | 100% |

The model stage has not been re-run on the new narrations. On the same seeds with the earlier narrations it raised auto coverage from 53.6% to 60.3% and precision from 97.8% to 98.4%: 242 calls, 0 failures, 0.46 s median, $0. The larger gpt-oss-120b matched it on the seed it ran on.

A single-LLM-prompt baseline could not run: each prompt must carry the whole open-invoice book (8 to 10K tokens), over the provider's limit, and it grows with the ledger. Stage 4 sends only code-built candidates, about 550 tokens a call.

**What a reviewer can see live.** Each AI decision is shown with the model's reasoning next to the code's options. Accepting a suggestion for an unclear payer teaches the matcher that payer name; the next run auto-matches more, still only when amounts add up exactly (val seeds, second half of each statement: Hard-tier auto coverage 49.0% to 50.3%, wrong autos 12 to 10). All numbers, failure cases and method are on https://payment-matcher-six.vercel.app/eval.

**Limits.** Synthetic data I designed; real statements will differ. The narration parser is also checked on a public real statement set (CC0, bank narrations only, no invoices): on its val accounts it finds a clean payer name on 56.4% of NEFT, RTGS, IMPS and UPI rows and a wrong one on 0.9%. TDS rates match s.393 of the Income-tax Act 2025, but TDS on the pre-GST amount (2% on an 18% GST invoice is about 1.7% of the total) is not modelled yet. No bank or accounting connection, no login.

**With a real customer.** Run it in shadow mode on a redacted ledger, measure auto precision on their data, and only then let it auto-confirm.
