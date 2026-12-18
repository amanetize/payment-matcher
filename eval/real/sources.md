# Real statement sources

Every layout family used in any eval, where its files came from, and the basis on which they may be used. A family without a recorded basis is not used. Raw files are kept outside the repo; only labels and aggregate numbers are committed. No unmasked text is sent to any model.

| Family | Source | Basis for use | Era | Split | Notes |
|---|---|---|---|---|---|
| `kaggle_indfor_2015_19` | Kaggle "Bank Transaction Data" (apoorvwatsky); same file as `Data/bank.xlsx` in github.com/apoorvpatne10/bank-statement-analysis | CC0 public licence | 2015 to 2019 | train | One company, 10 accounts, names anonymised by the publisher. Holds account numbers, so it stays outside the repo. Pre-UPI (16 UPI rows), so it may not set the channel mix. |

## Still needed

The plan asks for at least 40 files from at least 10 families, with at least half of the train families from the last two years and carrying real UPI traffic. Add a row here, with its basis (public licence, or the account holder's written consent), before a file is used.
