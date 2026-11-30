# Decision log

## 2026-11-30: One Vercel project, Next.js at the repo root, Python functions in api/
- Options: (a) Next.js and Python in one project, (b) static frontend plus Python functions, (c) engine in TypeScript.
- Chose (a), as the plan says. Vercel deploys any file in api/ with a `handler` class as a Python function next to the Next.js site, with no extra config.
- Fallback if the first deploy fails: (b), then (c).

## 2026-11-30: Hello-world function uses only the Python standard library
- requirements.txt is empty, so the first deploy has the fewest moving parts.

## 2026-11-30: Matcher code will live in engine/ inside this repo
- Vercel bundles only files inside the project root, so api/match.py can import engine/ only if engine/ sits in this repo.
- The matcher is being built separately in matcher/. When it is ready it gets copied in as engine/.
