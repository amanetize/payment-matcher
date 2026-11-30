# Payment Matcher

Proposes which bank payment covers which invoice(s). Rentesy take-home.

## Layout
- `app/` Next.js pages (the UI). `app/page.tsx` is the home page, `app/layout.tsx` wraps every page.
- `api/` Python functions. Vercel serves `api/hello.py` at `/api/hello`.
- `engine/` the matcher (added later).
- `docs/decision-log.md` choices made and why.

## Run locally
    npm install
    npx vercel dev      # runs the Next.js site and the Python functions together

`npm run dev` runs only the Next.js part, so `/api/hello` will 404 there.
