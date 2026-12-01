# Held-out LLM evaluation (tier 3)

Model: groq / openai/gpt-oss-20b. Seeds [4, 5, 6, 7, 8] (held out, never tuned on). One run per seed, temperature 0.
Each column is the mean of per-seed metrics.

## Final pipeline with and without stage 4

| Metric | Rules only (stages 0 to 3) | Final + LLM (stage 4) |
|---|---|---|
| Auto precision | 0.978 | 0.984 |
| Wrong auto rate | 0.012 | 0.010 |
| Auto coverage | 0.536 | 0.603 |
| Review recall, top 3 | 0.853 | 0.835 |
| Exact match | 0.808 | 0.818 |
| Allocation F1 | 0.850 | 0.859 |
| Status accuracy | 0.963 | 0.908 |

LLM calls: 242 (0 failed), 14.8% of payments, 133,405 tokens, cost $0 (free tier). Latency p50 0.46s, p95 0.68s (mean over seeds).

Status accuracy drops because of how the truth labels are set, not because of more mistakes. Payments whose payer name differs from the customer are labelled "expected: review", since rules cannot resolve them. Stage 4 resolves most of these correctly and sends them to auto, which counts as a status miss even when the match is right. Auto precision, exact match and allocation F1 all go up. Review recall drops slightly for a related reason: the payments stage 4 moves to auto were among the easier review cases, so the ones left in review are harder.

## Reference: groq / openai/gpt-oss-120b on seed(s) [4]

The larger model ran out of free daily tokens after these seeds. Same seeds, side by side:

| Metric | Rules only | Final + gpt-oss-20b | Final + gpt-oss-120b |
|---|---|---|---|
| Auto precision | 0.972 | 0.980 | 0.980 |
| Wrong auto rate | 0.015 | 0.012 | 0.012 |
| Auto coverage | 0.541 | 0.621 | 0.624 |
| Review recall, top 3 | 0.844 | 0.833 | 0.832 |
| Exact match | 0.795 | 0.813 | 0.813 |
| Allocation F1 | 0.846 | 0.861 | 0.861 |
| Status accuracy | 0.960 | 0.893 | 0.890 |

## B1 (single-prompt LLM baseline): not run

Each B1 prompt carries the whole open-invoice list (about 310 invoices, roughly 8K to 10K tokens on tier 3). Groq's free tier rejects any request above 8K tokens a minute (HTTP 413), so B1 cannot run there without changing the baseline. That size is itself a finding: one prompt per payment does not scale with the invoice book, while stage 4 sends only code-made candidates (about 550 tokens a call).
