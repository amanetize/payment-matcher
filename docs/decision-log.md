# Decision log

## 2026-11-30: One Vercel project, Next.js at the repo root, Python functions in api/
- Options: (a) Next.js and Python in one project, (b) static frontend plus Python functions, (c) engine in TypeScript.
- Chose (a), as the plan says. Vercel deploys any file in api/ with a `handler` class as a Python function next to the Next.js site, with no extra config.
- Fallback if the first deploy fails: (b), then (c).

## 2026-11-30: Hello-world function uses only the Python standard library
- requirements.txt is empty, so the first deploy has the fewest moving parts.

## 2026-11-30: Matcher code will live in engine/ inside this repo
- Vercel bundles only files inside the project root, so api/match.py can import engine/ only if engine/ sits in this repo.
- The matcher was built and evaluated separately, then moved in as engine/ with its eval/ and tests/. Engine decisions are in engine-decisions.md.

## 2026-11-30: /api/match takes CSV text as JSON, samples are static files
- The page fetches the sample CSVs from `public/samples/` and posts their text to `/api/match`, the same path an upload takes. One code path, and reviewers can download the sample files.
- Samples are held-out seed 4 of each tier. Their answer key ships too, so the page can show how many auto matches agree with it. That is a demo aid, not the eval. The eval numbers come from `eval/results/`.

## 2026-11-30: Model stage off by default, capped per request
- Code stages always run (free, under a second). The model runs only when the user ticks the box and `GROQ_API_KEY` is set.
- The engine's client counts only successful calls toward its cap, so a bad key would retry on every unclear payment. `api/match.py` wraps it to cap attempts (12) and time (45 s) per request. Remaining payments keep the code result, and the page says so.
- Per-IP limit (5 runs an hour) is in memory, so it is best effort. The real guard is the spend limit in the provider console.
- Considered caching model results for the samples so reviewers never trigger a call. Left for later: it needs a frozen run from the eval thread.

## 2026-11-30: Review decisions stay in the browser
- Accept and reject are kept in page state only, with CSV export. No database, no auth, as the plan scopes it.
