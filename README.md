# Payment Matcher

Proposes which bank payment covers which invoice(s), and sends the unclear ones to a person.
Built for the Rentesy Forward Deployed AI Engineer take-home.

**Live:** https://payment-matcher-six.vercel.app/ · **Submission note:** [NOTE.md](NOTE.md)

## The problem

A small business sends invoices. The bank statement shows `UPI/SHARMA T/75,000` and `NEFT/GUPTA/17,000`, with no invoice numbers.
The first is three invoices paid together. The second is 1,000 short: tax deducted at source, bank charges, or a part payment.
Someone matches these by hand every month. This tool proposes the matches, marks the confident ones, and queues the rest with a reason.

## How it works

```
invoices.csv + bank.csv
   │
   ▼  Stage 0  normalize: amounts to integer paise, dates to ISO, narration → payer, channel, reference
   ▼  Stage 1  direct: invoice reference in narration, or exact amount + one name match
   ▼  Stage 2  lump sum: resolve payer to customer, subset-sum over their 12 oldest open invoices (≤ 6 per set)
   ▼  Stage 3  hypotheses: short pay (TDS rates, bank charges), part payment, advance
   ▼  Stage 4  model, only when flagged: resolve a messy payer name, break a tie between code-built sets
   ▼  Route    auto · review (top-3 suggestions + reason) · unmatched
```

Rules that shape it:
- **Code decides amounts.** The model picks among options the code built. Any set that does not sum to the payment is rejected.
- **Precision over coverage in the auto tier.** A wrong confident match is the costly error, so ties, hypotheses and weak payer matches go to review.
- **The model is rare.** About 15% of payments on the hardest tier need it. Narrations are masked (account numbers, UPI handles) before sending.
- **Every AI decision is visible.** Turn on the AI step and each payment it touched gets an AI badge; its detail shows the question, the model's answer and reasoning, and the code's options in the code's own order.
- **It learns payer names from the reviewer.** Accepting a suggestion for a payer the code could not place stores that payer name for that customer (browser only, listed under "Learned payer names", removable). Next run the payer counts as known, but invoices are still matched only when amounts add up exactly. Bulk accepts do not teach.

The `/eval` page shows the held-out numbers, the AI-step comparison, the learning-loop test and the main failure cases.

## Results (held-out seeds 4 to 8)

Hardest tier, 1,639 payments. Full tables for all tiers, with ranges and failure examples, are in [`eval/results/report.md`](eval/results/report.md) (code stages) and [`eval/results/llm_report.md`](eval/results/llm_report.md) (model stage). To rerun them, see [Reproduce the numbers](#reproduce-the-numbers).

| | Rules only (B0) | Code stages 0 to 3 | + model (stage 4) |
|---|---|---|---|
| Auto-match precision | 97.9% | 97.8% | **98.4%** |
| Wrong confident matches (share of all payments) | 0.9% | 1.2% | 1.0% |
| Auto coverage | 39.8% | 53.6% | **60.3%** |
| Payments fully right | 46.2% | 80.8% | **81.8%** |
| Allocation F1 | 44.8% | 85.0% | 85.9% |
| Look-alike traps sent to review | 0% | 100% | 100% |
| Right answer in top 3 (review) | n/a | 85.3% | 83.5% |

Model: Groq `openai/gpt-oss-20b`, temperature 0, one run per seed. 242 calls (14.8% of payments), 0 failures, latency p50 0.46 s / p95 0.68 s, $0 on the free tier.
`gpt-oss-120b` on seed 4 gave the same precision, exact match and F1 as the 20b model; it hit the free daily token limit after that.
Top-3 recall dips because the model moves the easier review cases (payer name differs from customer) to auto, leaving harder ones in review.

**Single-prompt baseline (B1): not run, and that is the finding.** One prompt per payment must carry the whole open-invoice book
(about 310 invoices, 8 to 10K tokens on tier 3), which Groq's free tier rejects (HTTP 413). It grows with the ledger.
Stage 4 sends only code-built candidates, about 550 tokens a call.

Typical tier (807 payments): auto coverage 64.8% → 90.4%, payments fully right 69.8% → 98.9%, precision 99.4%.

**Main failure modes** (from the held-out run, not tuned on):
- Part payments or advances with a round amount that happens to equal a set of open invoices get auto-matched wrongly.
- Lump sums go to review when invoices still waiting in review create a second exact solution. This costs coverage, not precision.
- Part payments without a reference: the right invoice is often not in the top 3.

## Trade-offs and limits

- **Standard library Python only** (difflib for names, no pandas). The engine runs unchanged in the eval and in a Vercel function.
- **Batch run, no confirmed state.** Auto matches reduce invoice balances; review items do not until a person accepts them.
- **TDS rates (0.1, 1, 2, 10%) match s.393 of the Income-tax Act 2025.** Known gap: real TDS is on the pre-GST amount (2% on an 18% GST invoice is about 1.7% of the total). The engine and the synthetic data both apply it to the full invoice, so this is not modelled yet.
- **Public link, capped model.** Model stage is off by default; 16 calls and 45 s per request, 5 runs per IP per hour, plus a provider spend limit.
- **Synthetic data, designed by me.** Narrations follow common UPI, NEFT and IMPS formats but are not copied from real statements.

## What's next

1. Shadow mode on a redacted real ledger: measure auto precision on their data before allowing auto-confirm.
2. Model TDS on the pre-GST base (needs a tax column on invoices).
3. Persist review decisions so accepted matches free up invoices for later payments.
4. Use customer payment history (usual payer names, usual deductions) to cut review volume.

## Layout

- `engine/` the matcher, Python standard library only. Used by the API and the eval alike.
- `api/match.py` Python function at `/api/match`. Reads the two CSVs, runs the engine, returns JSON.
- `app/page.tsx` pick a sample or upload two CSVs, then call `/api/match`.
- `app/Results.tsx` summary, queue tabs, accept and reject, AI decision panel, payer learning, CSV export.
- `app/eval/page.tsx` the evaluation page (static figures from `eval/results/`).
- `app/types.ts` shapes of the API's JSON, plus small helpers. `app/layout.tsx` wraps every page.
- `eval/` synthetic data generator, metrics, reports, the B1 single-prompt baseline and the learning-loop test.
- `eval/data/` tiers 1 to 3, seeds 1 to 8, each with `invoices.csv`, `bank.csv` and `truth.json`. Seeds 1 to 3 were used for tuning; 4 to 8 are held out.
- `eval/results/` output of the last full run, including raw model outputs per seed.
- `tests/` unit tests for the engine.
- `public/samples/tier1..3/` held-out seed 4 of each tier, with `answers.json` as the answer key.
- `docs/decision-log.md` (app) and `docs/engine-decisions.md` (matcher): choices made and why.

## Run locally

    npm install
    npx vercel dev      # Next.js site and Python functions together

`npm run dev` runs only Next.js, so `/api/match` will 404.

To enable the model stage, set `GROQ_API_KEY` (locally in `.env.local`, or in Vercel under Settings, Environment Variables).
Model defaults to `openai/gpt-oss-20b` (the evaluated one); override with `GROQ_MODEL`.
Without it the app runs the code stages only. Limits: `LLM_CALLS_PER_REQUEST`, `LLM_TIME_BUDGET_S`, `LLM_RUNS_PER_IP_PER_HOUR`.

## Reproduce the numbers

Python 3.10 or later, no packages to install. From the repo root:

    python -m unittest discover tests        # engine tests
    python -m eval.run_eval                  # code stages and B0 on all tiers and seeds, writes eval/results/report.md
    python eval/run_learning_eval.py . eval/data   # learning-loop test (Hard tier, second half)

The code-stage numbers are deterministic, so `report.md` should come out the same apart from its timestamp.
The model stage needs a key and makes about 250 calls on Groq's free tier:

    python -m eval.run_llm_eval --dry-run    # count the calls, no network
    LLM_PROVIDER=groq GROQ_API_KEY=... python -m eval.run_llm_eval --model openai/gpt-oss-20b --tier 3 --seeds 4 5 6 7 8 --b1-sample 0
    python -m eval.llm_report                # rebuild eval/results/llm_report.md

To make new data: `python -m eval.generate` (see its `--help`).
