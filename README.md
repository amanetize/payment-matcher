# Payment Matcher

Proposes which bank payment covers which invoice(s). Rentesy take-home.

## Layout
- `app/page.tsx` home page: pick a sample or upload two CSVs, then call `/api/match`.
- `app/Results.tsx` summary strip, filter tabs, results table, review actions (accept, reject), CSV export.
- `app/types.ts` shapes of the API's JSON, plus two small helpers (rupee formatting, comparing matches).
- `app/globals.css` all styling. `app/layout.tsx` wraps every page.
- `api/match.py` Python function at `/api/match`. Reads the two CSVs, runs the engine, returns JSON.
- `api/hello.py` the first deploy check, kept for reference.
- `engine/` the matcher. A copy of `matcher/engine/` (the source of truth). Do not edit here; copy it in again.
- `public/samples/tier1..3/` sample data (held-out seed 4 of each tier) with `answers.json`, the answer key.
- `docs/decision-log.md` choices made and why.

## Run locally
    npm install
    npx vercel dev      # runs the Next.js site and the Python functions together

`npm run dev` runs only the Next.js part, so `/api/match` will 404 there.

## The model stage (optional)
Set `GROQ_API_KEY` in Vercel (Project, Settings, Environment Variables), then redeploy.
Without it the app works with the code stages only and the checkbox says "not configured".
Limits per request: 12 model calls and 45 seconds (`LLM_CALLS_PER_REQUEST`, `LLM_TIME_BUDGET_S`).
Per IP: 5 model runs an hour, best effort (`LLM_RUNS_PER_IP_PER_HOUR`). Also set a spend limit in the Groq console.
