// Evaluation: the held-out numbers behind the matcher, so a reviewer does not need the repo.
// Static on purpose. Figures come from matcher/eval/results/report.md, llm_report.md and the learning-loop run
// (run 2026-11-30). Synthetic data, small N: read them as evidence of behaviour, not as a production forecast.

import type { Metadata } from "next";
import Link from "next/link";
import ThemeToggle from "../ThemeToggle";

export const metadata: Metadata = {
  title: "Evaluation",
  description: "Held-out results for the payment matcher: rules vs the full pipeline, the AI step, learning from corrections, and where it still fails.",
  alternates: { canonical: "/eval" },
};

type Row = [string, string, string, string?];

// Held-out test seeds 4 to 8. Mean over seeds, min to max in brackets.
const TIERS: { name: string; n: number; detail: string; rows: Row[] }[] = [
  {
    name: "Clean", n: 545, detail: "Mostly one payment per invoice, references in the narration.",
    rows: [
      ["Auto precision", "100.0%", "100.0%"],
      ["Wrong auto rate", "0.0%", "0.0%"],
      ["Auto coverage", "89.6%", "93.1%"],
      ["Exact match", "95.4%", "99.8%"],
      ["Allocation F1", "92.9%", "99.8%"],
      ["Review recall, top 3", "n/a", "100.0%"],
    ],
  },
  {
    name: "Typical", n: 807, detail: "Missing references, lump sums, misspelled payers.",
    rows: [
      ["Auto precision", "99.6%", "99.4%"],
      ["Wrong auto rate", "0.3%", "0.5%"],
      ["Auto coverage", "64.8%", "90.4%"],
      ["Exact match", "69.8%", "98.9%"],
      ["Allocation F1", "57.8%", "98.9%"],
      ["Review recall, top 3", "n/a", "97.5%"],
    ],
  },
  {
    name: "Hard", n: 1639, detail: "Short pays, part payments, advances, look-alike amounts, traps.",
    rows: [
      ["Auto precision", "97.9%", "97.8%"],
      ["Wrong auto rate", "0.9%", "1.2%"],
      ["Auto coverage", "39.8%", "53.6%"],
      ["Exact match", "46.2%", "80.8%"],
      ["Allocation F1", "44.8%", "85.0%"],
      ["Trap payments sent to review", "0.0%", "100.0%"],
      ["Review recall, top 3", "n/a", "85.3%"],
    ],
  },
];

const LLM_ROWS: Row[] = [
  ["Auto precision", "97.8%", "98.4%", "up"],
  ["Wrong auto rate", "1.2%", "1.0%", "up"],
  ["Auto coverage", "53.6%", "60.3%", "up"],
  ["Exact match", "80.8%", "81.8%", "up"],
  ["Allocation F1", "85.0%", "85.9%", "up"],
  ["Review recall, top 3", "85.3%", "83.5%", "down"],
  ["Status accuracy", "96.3%", "90.8%", "label"],
];

const FAILURES: { what: string; count: number; example: string; why: string }[] = [
  {
    what: "Part payment, right invoice not in the top 3", count: 78,
    example: "SINGH AUTO PATRS pays ₹2,500. Truth: part of INV-1105. Suggested: INV-1124, an open invoice of exactly ₹2,500.",
    why: "A part payment that happens to equal another open invoice looks like a clean full payment. Nothing in the narration separates them.",
  },
  {
    what: "Lump sum sent to review instead of auto", count: 44,
    example: "MEHTA T pays ₹85,782 for five invoices. The right set was the top suggestion, but the payer name was too short to be sure.",
    why: "Safe miss: the answer is one click away. Learned payer names target exactly this.",
  },
  {
    what: "One-to-one payment sent to review", count: 23,
    example: "REDDY AGRO FOODS PVT L pays ₹7,000 for INV-1011. Correct top suggestion, held back because the payer match was not confident.",
    why: "Safe miss, same cause as above.",
  },
  {
    what: "Wrong auto: lump sum", count: 8,
    example: "SHARMA ELECTRICALS pays ₹52,000. Truth: three invoices. Applied: one other invoice of exactly ₹52,000.",
    why: "Two different invoice sets add up to the same total. Code saw only one of them inside its search bounds.",
  },
  {
    what: "Wrong auto: part payment", count: 8,
    example: "KAPOOR F pays ₹13,000 as part of INV-1336. Applied in full to INV-1211, which is exactly ₹13,000.",
    why: "Same look-alike as the top failure, but the payer was confident, so it auto-applied. The main source of wrong autos.",
  },
  {
    what: "Payer differs, right customer not in the top 3", count: 7,
    example: "KHAN FASHIONS pays ₹42,000 for another customer's INV-1051.",
    why: "A sister concern with an unrelated name. The AI step and learned payer names are the fix.",
  },
];

function Delta({ dir }: { dir?: string }) {
  if (dir === "up") return <span className="delta up">better</span>;
  if (dir === "down") return <span className="delta down">worse</span>;
  if (dir === "label") return <span className="delta">see note</span>;
  return null;
}

export default function EvalPage() {
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="topbar">
        <div className="topbar-in">
          <Link className="brand" href="/">
            <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
              <rect x="1" y="3" width="9" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <rect x="12" y="3" width="9" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <path d="M4 8h3M4 11h3M15 8h3M15 11h3M8.5 14.5h5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            Payment Matcher
          </Link>
          <span className="topbar-right">
            <Link className="toplink" href="/">Run the matcher</Link>
            <ThemeToggle />
          </span>
        </div>
      </header>

      <main className="wrap eval" id="main" tabIndex={-1}>
        <section className="eval-hero">
          <p className="eyebrow">Evaluation</p>
          <h1>How often it is right, and what it does when it is not sure.</h1>
          <p className="lede">
            Scored on held-out data the matcher was never tuned on: 5 seeds per difficulty tier, about 3,000 payments
            in all. The number that matters most is <b>auto precision</b>, because an auto match is applied without a
            person looking. Everything uncertain should land in review with the right answer in the top 3.
          </p>
          <p className="hint">
            Synthetic data designed by the author, small N. Real bank data will behave differently. Run on
            30 November 2026.
          </p>
        </section>

        <section className="eval-kpis" aria-label="Headline numbers, Hard tier, held-out seeds">
          <div className="kpi neutral"><span className="kpi-label">Auto precision, Hard</span><b>98.4%</b><span className="kpi-sub">with the AI step · 97.8% code only</span></div>
          <div className="kpi neutral"><span className="kpi-label">Auto coverage, Hard</span><b>60.3%</b><span className="kpi-sub">with the AI step · 53.6% code only · 39.8% rules</span></div>
          <div className="kpi neutral"><span className="kpi-label">Exact match, Typical</span><b>98.9%</b><span className="kpi-sub">rules-only baseline: 69.8%</span></div>
          <div className="kpi neutral"><span className="kpi-label">AI step cost</span><b>14.8%</b><span className="kpi-sub">of payments need a call · ~550 tokens each · p95 0.68s</span></div>
        </section>

        <section className="card" aria-labelledby="t-rules">
          <h2 id="t-rules">Rules baseline vs the code pipeline</h2>
          <p className="muted">
            <b>Rules</b> (B0) is what a bookkeeper&apos;s spreadsheet does: invoice number in the narration, or a unique exact
            amount. <b>Code pipeline</b> adds payer-name matching, a bounded lump-sum solver and short-pay hypotheses
            (deductions, bank charges, part payments, advances). No model.
          </p>
          <div className="eval-tiers">
            {TIERS.map((t) => (
              <div key={t.name} className="eval-tier">
                <h3>{t.name} <span className="muted">· {t.n.toLocaleString("en-IN")} payments</span></h3>
                <p className="hint">{t.detail}</p>
                <div className="eval-scroll" tabIndex={0}>
                  <table className="eval-table">
                    <caption className="sr-only">{t.name} tier, rules vs code pipeline</caption>
                    <thead><tr><th scope="col">Metric</th><th scope="col" className="num">Rules</th><th scope="col" className="num">Code pipeline</th></tr></thead>
                    <tbody>
                      {t.rows.map(([m, a, b]) => (
                        <tr key={m}><th scope="row">{m}</th><td className="num">{a}</td><td className="num"><b>{b}</b></td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ))}
          </div>
          <p className="hint">
            On Typical and Hard the pipeline auto-matches far more for a small rise in wrong autos (0.3 points). Every
            trap payment (identical amounts open on two invoices) goes to review instead of being guessed.
          </p>
        </section>

        <section className="card" aria-labelledby="t-llm">
          <h2 id="t-llm">The AI step: code only vs code plus model</h2>
          <p className="muted">
            Hard tier, held-out seeds 4 to 8, Groq <code>gpt-oss-20b</code>, temperature 0. The model is called only for
            the 15% of payments where code is unsure, and only to name the payer or rank options code already built.
          </p>
          <div className="eval-scroll" tabIndex={0}>
            <table className="eval-table">
              <caption className="sr-only">Hard tier, code only vs code plus model</caption>
              <thead><tr><th scope="col">Metric</th><th scope="col" className="num">Code only</th><th scope="col" className="num">Code + AI step</th><th scope="col">Change</th></tr></thead>
              <tbody>
                {LLM_ROWS.map(([m, a, b, d]) => (
                  <tr key={m}><th scope="row">{m}</th><td className="num">{a}</td><td className="num"><b>{b}</b></td><td><Delta dir={d} /></td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="eval-notes">
            <li>242 calls, none failed, about 133K tokens, free tier. A larger model (<code>gpt-oss-120b</code>) scored the same on the seed it could finish.</li>
            <li>
              Status accuracy falls because of how the answer key labels payers who differ from the customer name:
              &ldquo;expected review&rdquo;. The model resolves most of them correctly and code then auto-applies, which
              counts as a status miss even when the match is right.
            </li>
            <li>Review recall dips because the payments the model moves to auto were the easier review cases.</li>
            <li>
              Not run: a single-prompt LLM baseline. Each prompt would carry the whole open-invoice book (8K to 10K
              tokens), over the free tier&apos;s limit. That size is the finding: one big prompt per payment does not scale
              with the ledger, while the AI step sends only code-made candidates.
            </li>
          </ul>
        </section>

        <section className="card" aria-labelledby="t-learn">
          <h2 id="t-learn">Learning from corrections</h2>
          <p className="muted">
            When a reviewer accepts a suggestion for a payer the code could not place, the matcher remembers that payer
            name. To test it fairly, a simulated reviewer accepted the correct suggestion on unclear payers in the
            <b> first half</b> of each held-out statement. Only the <b>second half</b> is scored.
          </p>
          <div className="eval-scroll" tabIndex={0}>
            <table className="eval-table">
              <caption className="sr-only">Hard tier, second half of each statement, with and without learned payer names</caption>
              <thead><tr><th scope="col">Hard tier, second halves (821 payments)</th><th scope="col" className="num">No learning</th><th scope="col" className="num">With learned names</th></tr></thead>
              <tbody>
                <tr><th scope="row">Auto matches</th><td className="num">425</td><td className="num"><b>439</b></td></tr>
                <tr><th scope="row">Auto coverage</th><td className="num">51.8%</td><td className="num"><b>53.5%</b></td></tr>
                <tr><th scope="row">Auto precision</th><td className="num">97.2%</td><td className="num"><b>97.7%</b></td></tr>
                <tr><th scope="row">Wrong autos</th><td className="num">12</td><td className="num"><b>10</b></td></tr>
              </tbody>
            </table>
          </div>
          <p className="hint">
            66 names learned across 5 seeds; 13 were seen again in a second half. Small but safe: coverage went up and
            wrong autos went down, because a learned name only settles who paid, and invoice amounts must still add up
            exactly. Clean and Typical tiers have almost no unclear payers, so nothing changed there. In real use the
            same customers pay every month, so names repeat far more than in a two-month synthetic statement.
          </p>
        </section>

        <section className="card" aria-labelledby="t-fail">
          <h2 id="t-fail">Where it still fails</h2>
          <p className="muted">Top failure categories for the code pipeline, all tiers, held-out seeds. Counts are payments.</p>
          <ol className="eval-fails">
            {FAILURES.map((f) => (
              <li key={f.what}>
                <div className="fail-head"><b>{f.what}</b><span className="count">{f.count}</span></div>
                <p className="small"><code className="fail-eg">{f.example}</code></p>
                <p className="small muted">{f.why}</p>
              </li>
            ))}
          </ol>
          <p className="hint">
            Next fix to try: when a payment equals one open invoice exactly but the payer has a part-paid
            older invoice, send it to review instead of auto. That targets the largest wrong-auto group.
          </p>
        </section>

        <section className="card" aria-labelledby="t-method">
          <h2 id="t-method">Method</h2>
          <dl className="eval-method">
            <dt>Data</dt>
            <dd>
              A generator builds invoice books and bank statements with known answers: 3 tiers (10, 20 and 30 customers),
              8 seeds each. Narrations mimic NEFT, RTGS, IMPS and UPI formats, with typos, truncation, owner names and
              sister concerns. Seeds 1 to 3 were used for tuning; 4 to 8 only for the numbers on this page.
            </dd>
            <dt>Pipeline</dt>
            <dd>
              Stage 0 screens non-invoice credits (interest, refunds). Stage 1 matches invoice references and unique exact
              amounts. Stage 2 resolves the payer and searches invoice combinations that add up exactly. Stage 3 tests
              short-pay hypotheses. Stage 4, the AI step, is called only when code is unsure.
            </dd>
            <dt>Guardrails</dt>
            <dd>
              The model never computes amounts and can only pick from options code produced. Anything it picks is
              re-checked in code. A tie-break never auto-applies; a named payer auto-applies only when code finds exactly
              one invoice set for that customer that adds up to the paisa. Narrations are masked (account numbers, UPI
              handles) before any call.
            </dd>
            <dt>Metrics</dt>
            <dd>
              <b>Auto precision</b>: share of auto matches whose invoice allocation is exactly right. <b>Auto coverage</b>:
              share of all payments auto-matched. <b>Exact match</b>: the auto match, or the top review suggestion, equals
              the answer. <b>Allocation F1</b>: overlap of (invoice, amount) pairs. <b>Review recall, top 3</b>: for review
              items with a known answer, how often it is among the three suggestions.
            </dd>
          </dl>
        </section>
      </main>
      <footer className="site-footer wrap">
        Numbers from the repository&apos;s evaluation scripts. <Link href="/">Back to the matcher</Link>.
      </footer>
    </>
  );
}
