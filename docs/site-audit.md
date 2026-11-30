# Site audit: Payment Matcher (30 Nov 2026)

Scope: the whole front end (landing, sample picker, upload, loading/error/empty states, results, review detail, invoices view, guided tour) in light and dark, at 1280px, 390px and 320px wide. Engine and API logic were not changed.

Guides followed: WCAG 2.2 AA, web.dev / Lighthouse 12 (performance, accessibility, best practices, SEO), axe-core 4 rules (WCAG 2.0/2.1/2.2 A+AA plus best practice), and a design pass for hierarchy, states and theme parity.

## Scores

Lighthouse, production build served locally with the real Python API. "Before" is the build with the guided tour, prior to this audit.

| | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Mobile, before | 74 | 100 | 96 | 100 |
| Mobile, after | **97** | **100** | **100** | **100** |
| Desktop, before | 84 | 100 | 96 | 100 |
| Desktop, after | **100** | **100** | **100** | **100** |

Cumulative layout shift: 0.614 to **0** on mobile (0.328 to 0 on desktop). LCP 0.8 s mobile, 0.2 s desktop.

axe-core, 18 page states (landing, results, open review row, decisions made, invoices view, tour; light and dark; desktop and phone): before: 2 rules failing (label-in-name on the sample cards in every state, unsupported `aria-expanded` on table rows in every results state); **after: 0 violations in all 18 states.**

## What was fixed

**Accessibility (WCAG 2.2 AA)**
- Sample cards had an `aria-label` that hid their visible text from speech-input users (2.5.3 Label in Name). Removed; same for the tour's "Skip tour".
- Payment rows used `aria-expanded` on a table row, which screen readers do not support (4.1.2). Each row now starts with a real disclosure button (`aria-expanded`, `aria-controls`); the whole row still opens on click.
- Bank payments / Invoices switch claimed to be tabs without tab behaviour. Now a labelled toggle group with `aria-pressed`.
- Guided tour is now a proper modal: focus is kept inside the card, Escape closes it, and focus returns to where it was (2.1.2, 2.4.3).
- Added a skip link, a `header` / `main` / `footer` landmark structure, and table captions (2.4.1, 1.3.1).
- Screen-reader announcements: a status region says when matching starts and reads the result counts when it finishes; keyboard focus moves to the Results heading (4.1.3).
- Text inputs, the sort menu and the upload drop zones had borders at about 1.3:1. Now 3:1 or better in both themes (1.4.11 Non-text Contrast). Placeholder text uses the muted token (4.5:1+).
- "Accepted" badge was white on light blue in dark mode. Now uses a dark ink token (8.4:1).
- Small targets ("Skip tour", invoice payment links) raised to at least 24px (2.5.8 Target Size).
- The sticky top bar can no longer hide a focused element (`scroll-padding-top`, 2.4.11 Focus Not Obscured).
- Reduced motion: smooth scrolling, transitions, hover lifts and the tour animation are all turned off when the OS asks for less motion (2.3.3).
- Windows high-contrast mode: badges keep a border and the tour highlight stays visible.

**Light and dark**
- Added a light/dark switch in the top bar. With no choice saved the site follows the system; the choice is applied before first paint, so there is no flash.
- Every state was checked in both themes by axe colour-contrast and by screenshots.

**Mobile**
- Opening a review row on a phone made the whole page scroll sideways (145px at 390px wide, 215px at 320px). Fixed; wide suggestion tables now scroll inside their own box. No horizontal page scroll at 320px in any state.

**Performance**
- The tour moved its highlight with `top/left`, which counted as layout shift on every step. It now moves with transforms (CLS 0).
- The main font file is preloaded.

**SEO, metadata, best practices**
- Fixed the missing favicon (a 404 in the console on every visit).
- Added: SVG favicon, Apple touch icon, Open Graph and Twitter card image (1200x630) with alt text, canonical URL, full description, `theme-color` for both themes, `color-scheme`, web manifest, `robots.txt`, `sitemap.xml`, `lang="en-IN"`.
- Added a styled 404 page and a crash page (error boundary) so neither falls back to a blank framework screen.

**Design**
- Search placeholder shortened so it no longer truncates mid-word.
- Footer separated from the content with a rule and spacing.

## What remains (known, low impact)

- Lighthouse flags about 51 KB of unused JavaScript and 14 KB of legacy polyfills. Both come from the Next.js framework bundle, not app code.
- Simulated mobile total blocking time is about 200 ms (hydrating the page); the live site measures the same.
- The results table is a custom pattern; it was tested with axe and keyboard, but not with a physical screen reader (VoiceOver / NVDA). A 10-minute VoiceOver pass is the next useful check.
- Review decisions live only in the browser tab (by design; the page says so and offers CSV export).

## How it was checked

- `lighthouse` 12 (mobile and desktop presets) against `next build && next start`, with `/api/match` served by `api/match.py`.
- Playwright + axe-core across the 18 states listed above, plus scripted keyboard checks: skip link is the first Tab stop, running a sample by keyboard lands focus on Results, row toggle opens the detail, Tab stays inside the tour, Escape closes it.
- Horizontal overflow measured at 1280, 390 and 320px in both themes.
