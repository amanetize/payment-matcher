# Real-data research (17 Dec 2026)

Goal: find real data to test or ground Payment Matcher, which today runs only on synthetic ledgers.

## Bottom line

No public dataset pairs real invoices with real bank payments and the right answer. That data is private by nature (customer names, amounts, account numbers). What exists falls into three useful groups:

1. **Real bank narrations, no invoices.** Good for testing Stage 0 (parsing payer, channel, reference) on real text.
2. **Labelled reconciliation datasets, synthetic.** Good for a second, independent benchmark that I did not design.
3. **Published numbers from real ledgers.** Good for checking whether the synthetic scenario mix is realistic.

## 1. Real bank narration data

| Dataset | What it is | Size | Licence | Use for us |
|---|---|---|---|---|
| [Bank Transaction Data (Kaggle, apoorvwatsky)](https://www.kaggle.com/datasets/apoorvwatsky/bank-transaction-data) | Extracted real statements of several Indian bank accounts: date, narration, cheque no., withdrawal, deposit, balance | 116,201 rows | CC0 | Run Stage 0 on the deposit rows. Measure how often channel and payer are parsed. No invoices, so no match accuracy. |
| [Indian Bank Statement, one year (Kaggle)](https://www.kaggle.com/datasets/devildyno/indian-bank-statement-one-year/versions/1) | Debit and credit rows, card, ATM, UPI etc. | small | check page | Same, smaller. Provenance unclear. |
| [AgamiAI/Indian-Bank-Statements (Hugging Face)](https://huggingface.co/datasets/waseem13/Indian-Bank-Statements) | Synthetic statements in two layouts (separate Dr/Cr columns, single signed column) | 10K–100K | Apache-2.0 | Test that the CSV loader copes with both layouts. Synthetic. |
| [Indian Banking Transaction Text (Kaggle)](https://www.kaggle.com/datasets/coderanand/indian-banking-transaction-text-dataset) | 11,000 narrations with categories | 11K | check page | Synthetic. Low value. |

Caveat: the apoorvwatsky data has an account-number column. Use it only offline, never in the deployed app or in model prompts.

## 2. Labelled benchmark I did not design

[Fuzzy Invoice Reconciliation (Kaggle, MIT)](https://www.kaggle.com/datasets/abishek9324/fuzzy-invoice-reconciliation): 3,000 purchase-register rows vs 2,817 GSTR-2B rows, 3,150 ground-truth pairs, tagged by failure mode (typo, name variant, date shift, rounding, many-to-one credit notes, unmatched). Synthetic, India-specific, with a generator.
It is a different task (purchase register vs tax filing, not invoices vs bank), but its name-variant, rounding and many-to-one cases map onto Stages 1–3. Running the engine on it would answer the "you designed the difficulty yourself" criticism.

[FinBalance (arXiv 2606.15949)](https://arxiv.org/html/2606.15949v1): multi-document accounting reconciliation benchmark for LLMs (invoices, bank statements, payment advices), with a generator and 23 inconsistency codes. Broader than our task; worth citing, not worth porting.

## 3. Numbers from real ledgers (for calibrating the synthetic mix)

- **One-to-one vs one-to-many, real data.** A 2025 study ([J. Finance and Data Science, doi 10.1016/j.jfds.2025.100170](https://www.sciencedirect.com/science/article/pii/S2405918825000224)) used real Xero reconciliation history of one medium-sized business (Jan 2019 – Dec 2021). About **73% of matches were one-to-one and 27% one-to-many**. It reports beating Xero's own suggestions on the one-to-many cases. Data does not look public; only the shares are usable.
  Compare: tier 3 has 40% 1:1 and 20% lump sums. Our lump-sum share is in the right range; 1:1 is lower because the rest of tier 3 is deliberately hard cases.
- **Auto-match rates in industry.** Vendor material quotes a 70% median auto-match, 26% of users above 80% ([Trewup](https://www.trewup.com/blog/automation-of-cash-application-steps-kpis-and-tools)) and 98% for one vendor's own product ([Upflow](https://upflow.io/software/best-cash-application-software)). Vendor claims, not audited. Our 60% (hard) and 90% (typical) auto coverage sit in that band.
- **Misapplied payments.** IOFM benchmark: mean 6% of payments misapplied, about 4% for B2B ([IOFM, paywalled](https://www.iofm.com/ar/process-improvement/benchmarking/ar-benchmarks-cash-application); figure from the search snippet). Our wrong-confident rate is 1.0% of payments on the hard tier.
- **Indian MSME payment delays (why it matters).** Rajya Sabha reply, 27 Jul 2026: 2025-26 MSME dues reported ₹15,115 cr, paid ₹12,529 cr, outstanding ₹2,586 cr; 2,56,892 cases filed on MSME Samadhaan ([sansad.in PDF](https://sansad.in/getFile/annex/271/AS82_lw6Qzl.pdf?source=pqars)). New cases moved to the MSME ODR portal in Oct 2025.

## 4. Evidence check

The r/smallbusiness quote in the plan is real: the search index snippet for the [thread](https://www.reddit.com/r/smallbusiness/comments/1we8tom/whats_the_most_boring_repetitive_task_you_have_to/) shows "matching invoices to bank deposits is soul-draining busywork, especially when one payment covers three invoices". It was previously marked unverified.

## 5. Narration format check (possible fix)

Sources disagree on NEFT UTR length: [ProGST](https://progst.in/blog/ai-bank-statement-narration-categorization-tally) says 16 characters (first 4 = sender IFSC bank code) for NEFT and 22 for RTGS; [Terra Insight](https://www.terra-insight.com/insights/bank-statement-narration-pattern-classification-india/) says 22 for NEFT. UPI RRN is 12 digits in both.
Our generator wrote 19-character NEFT and 20-character RTGS references (corrected here: an earlier version of this note said 22). Checking against the real Kaggle narrations would settle it. Both sources also list aggregator settlements (Razorpay, PayU, Cashfree) arriving as bulk NEFT credits, a non-invoice credit type the generator could add.

## Suggested next steps

1. Download the CC0 Kaggle narration set, run Stage 0 on deposit rows, report parse rates. (Needs a Kaggle login to download.)
2. Run the engine on the Fuzzy Invoice Reconciliation set as an outside benchmark.
3. Add the 73/27 one-to-one/one-to-many figure to the eval page as a real-world reference point.
4. Mark the Reddit quote as verified in the plan and note.

## 6. Stage 0 on real narrations (run 17 Dec 2026)

Data: `Data/bank.xlsx` from github.com/apoorvpatne10/bank-statement-analysis (same file as the CC0 Kaggle set). 116,201 rows from 10 accounts of one Indian company, about 2015 to 2019, names anonymised by the publisher ("Indiaforensic", "Indfor"). 62,652 deposit rows, 29,779 distinct narrations. Kept outside the repo; it carries account numbers. Script and full output were in the session scratchpad, not committed.

Caveats: one company, pre-UPI era (16 UPI rows), and no invoices, so this tests parsing only, not matching.

**Biggest gap: real narrations are short.** 97% of real narrations are 30 characters or less (banks cut the field). 97% of our tier-3 synthetic narrations are longer than 30 (median 54). Payer text on real NEFT/RTGS/IMPS rows is mostly 3 or 6 characters (`BYA`, `TEC`, `INDFOR`, `DHARAMB`); in ours the median parsed payer is 12 characters. Our synthetic payer names are much easier to resolve than real ones.

**NEFT/RTGS reference length.** Real UTRs here are 16 characters (e.g. `AXISF15229040996`, `SBINH16139950217`) on 12,000 of about 14,300 rows; the rest are 10 to 15. Our generator wrote 19 (NEFT) and 20 (RTGS); it now writes 16. This settles section 5 for this bank and period.

**Parser results by narration family (deposit rows):**

| Family | Rows | Channel recognised | Payer found | Problem |
|---|---|---|---|---|
| CASHDEP | 17,004 | 0% | 100% | payer is the word `CASHDEP`; `CASH DEP` keyword misses the no-space form, so 27% of deposits are not flagged as cash |
| NEFT | 8,550 | 100% | 86% | payer often truncated or a title (`MR`) |
| RTGS | 5,816 | 100% | 84% | fine |
| IMPS | 4,471 | 100% | 2% | `IMPS 809712134438 FROM OX`: space-separated, parser splits only on `/ - \|` |
| TRF | 3,719 | 0% | 98% | payer is the whole string `TRF FROM INDIAFORENSIC SERVICES` |
| Empty / digits only | 4,149 | 0% | 0% | nothing to parse; correct to send to review |
| Card settlements (RUPAY, VISA, MASTER, MAESTRO), MICRO ATM, AEPS, BBPS, interest | about 4,500 | 0% | mixed | non-invoice credits not flagged; payer becomes the whole string |

Invoice references found: 0 (this company's customers did not put them in the narration, which is the case the matcher is built for). Non-invoice flagged: 0.2% of deposits.

**What to change:**
1. Parser: split on spaces too for IMPS and `TRF FROM`; take the text after `FROM`/`FRM`; strip the `TRF FROM` prefix.
2. Non-invoice keywords: add `CASHDEP`, `POS ACQ SETTL`, `INTERCHANGE`, `MICRO ATM`, `BBPS SETTLEMENT`, `INT:`.
3. Generator: add a truncation option (cut narrations at 25 to 30 characters) and 16-character UTRs, then re-run the eval. Expect lower auto coverage; that is the honest number.

## 7. Train, val and test splits, and the changes made on train (17 Dec 2026)

Splits are fixed in `eval/splits.py`. Every eval script refuses the test split unless given `--final-test`, and logs each such run to `eval/results/test_access.log`.

| | Train (look at anything, tune) | Val (aggregates only) | Test (final run only) |
|---|---|---|---|
| Synthetic seeds | 1 to 3 | 4 to 8 (the old held-out set, already read) | 9 to 13, never generated yet |
| Real accounts (deposit rows) | 3 accounts, 35,662 rows | 3 accounts, 15,173 rows | 4 accounts, 11,817 rows |

Honest caveat: section 6 was written from all real accounts before the split existed (aggregate counts and about 100 sample lines). The real test split is not fully unseen. The synthetic test seeds are.

Val by account is lopsided: it has almost no cash, card or AEPS rows, so the non-invoice rules are only checked on train. The test accounts hold most of the AEPS, micro-ATM and BBPS rows.

**Changes, all chosen from train:**
1. Parser: payer after `FROM`/`FRM` (IMPS and `TRF FROM`), cheque deposits skip the drawee bank code, a title alone (`Mr`, `MS`) is not a payer.
2. Non-invoice patterns (word-bounded, in `config.NON_INVOICE_PATTERNS`): `CASHDEP`, card acquiring settlements, interchange, micro ATM, BBPS, AEPS.
3. Names: a leading title is ignored when scoring; a cut-off name written without spaces matches as a prefix of the joined name (6 characters or more).
4. Generator: 16-character NEFT/RTGS references; bank-style cash and card credits for half of non-invoice credits (tiers 2 and 3); narrations cut at 25 to 35 characters for 30% (tier 2) and 50% (tier 3) of payments. Separate random stream, so invoices, amounts and answers are unchanged. These shares are my choice; the real set is one bank, 2015 to 2019, and modern UPI exports are often longer.

**Real narrations, before → after:**

| | Train | Val |
|---|---|---|
| Wire rows with a clean payer | 69.5% → 77.9% | 42.4% → 56.4% |
| Wire rows with a junk payer | n/a → 0.0% | n/a → 0.9% |
| IMPS `FROM X` rows, payer correct | 0% → 100% | 0% → 100% |
| `TRF FROM X` rows, payer correct | 0% → 100% | 0% → 100% |
| Non-invoice rows flagged | 0.1% → 99.8% | 2 rows only, not measurable |
| Customer payments wrongly flagged non-invoice | 0 | 1 row (was 1 before too) |

Remaining on val: most IMPS rows there use another layout (no `FROM`), and 0.9% of payers are junk. Not tuned further, by the val rule.

**Synthetic, code stages (Final), mean over seeds:**

| Tier | Split | Auto precision | Auto coverage | Payments fully right |
|---|---|---|---|---|
| 2 | val, old data | 99.4% | 90.4% | 98.9% |
| 2 | val, bank-style narrations | 99.4% | 88.4% | 98.8% |
| 2 | val, + name rules | 99.4% | 89.4% | 98.8% |
| 3 | val, old data | 97.8% | 53.6% | 80.8% |
| 3 | val, bank-style narrations | 97.9% | 50.1% | 79.4% |
| 3 | val, + name rules | 97.8% | 51.2% | 79.6% |

Tier 1 is unchanged (no truncation there). The parser changes alone changed no synthetic number. The cost of realistic narrations is about 2 to 3.5 points of auto coverage; precision holds. Most of the loss is invoice references and payer names cut off by the bank (train: 21 and 29 payments of about 2,400). Learning loop on val, tier 3: auto 402 → 413, correct 390 → 403 after learning.

Not re-run: the model stage (stage 4), which needs API calls.
