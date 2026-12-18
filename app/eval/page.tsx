// Evaluation: the validation numbers behind the matcher, so a reviewer does not need the repo.
// Static on purpose. Code-stage and learning-loop figures come from eval/results/report_val.md and
// eval/run_learning_eval.py (run 2026-12-17, val seeds 4 to 8, bank-style narrations). AI-step figures come from
// llm_report.md (run 2026-11-30, same seeds, earlier narrations; not re-run yet). Splits: eval/splits.py.
// Synthetic data, small N: read them as evidence of behaviour, not as a production forecast.

import type { Metadata } from "next";
import Link from "next/link";
import SiteHeader from "../SiteHeader";
import SiteFooter from "../SiteFooter";
import "./eval.css";
import v2 from "./v2-summary.json";

export const metadata: Metadata = {
  title: "Accuracy",
  description: "Validation results for the payment matcher: rules vs the full pipeline, the AI step, learning from corrections, and where it still fails.",
  alternates: { canonical: "/eval" },
};

type Row = [string, string, string, string?];

// Val seeds 4 to 8, run 2026-12-17. Mean over seeds.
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
      ["Auto coverage", "64.4%", "89.4%"],
      ["Exact match", "69.4%", "98.8%"],
      ["Allocation F1", "57.6%", "98.6%"],
      ["Review recall, top 3", "n/a", "97.8%"],
    ],
  },
  {
    name: "Hard", n: 1639, detail: "Short pays, part payments, advances, look-alike amounts, traps.",
    rows: [
      ["Auto precision", "97.8%", "97.8%"],
      ["Wrong auto rate", "0.9%", "1.1%"],
      ["Auto coverage", "38.1%", "51.2%"],
      ["Exact match", "44.4%", "79.6%"],
      ["Allocation F1", "43.2%", "84.2%"],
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
    what: "Part payment, right invoice not in the top 3", count: 80,
    example: "SINGH AUTO PATRS pays ₹2,500. Truth: part of INV-1105. Suggested: INV-1124, an open invoice of exactly ₹2,500.",
    why: "A part payment that happens to equal another open invoice looks like a clean full payment. Nothing in the narration separates them.",
  },
  {
    what: "Lump sum sent to review instead of auto", count: 62,
    example: "MEHTA T pays ₹85,782 for five invoices. The right set was the top suggestion, but the payer name was too short to be sure.",
    why: "Safe miss: the answer is one click away. Learned payer names target exactly this.",
  },
  {
    what: "One-to-one payment sent to review", count: 56,
    example: "REDDY AGRO FOODS PVT L pays ₹7,000 for INV-1011. Correct top suggestion, held back because the payer match was not confident.",
    why: "Safe miss, same cause as above. Narrations cut off by the bank add to this group: the reference or most of the name is gone.",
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
    what: "Payer differs, right customer not in the top 3", count: 10,
    example: "KHAN FASHIONS pays ₹42,000 for another customer's INV-1051.",
    why: "A sister concern with an unrelated name. The AI step and learned payer names are the fix.",
  },
];

// v2 (Phase 2): v1 scored on the new ledgers, with intervals over ledgers, not payments.
type Iv = { value: number | null; lo?: number | null; hi?: number | null; num?: number; den?: number };
type Target = { id: string; metric: string; op: string; value?: unknown; profile?: string; delta?: number };
const V2_ROWS: [string, string][] = [
  ["auto_precision", "Auto matches that are right"],
  ["auto_coverage", "Matched automatically"],
  ["wrong_confident_rate", "Wrong auto matches (all payments)"],
  ["payment_exact_match", "Payments fully right"],
  ["trap_handling", "Look-alike traps sent to review"],
];
const V2_NAMES: Record<string, string> = { easy: "Easy", medium: "Medium", hard: "Hard" };
const KNOB_TEXT: Record<string, string> = {
  field_width: "Bank field width (characters)", no_ref_share: "Payments without an invoice number",
  lump_share: "Share of lump sums", trap_share: "Share of look-alike traps",
};

function pctOf(x: number | null | undefined) {
  return x == null ? "n/a" : `${(100 * x).toFixed(1)}%`;
}

function Interval({ v }: { v: Iv | undefined }) {
  if (!v || v.value == null) return <>n/a</>;
  return (
    <>
      <b>{pctOf(v.value)}</b>
      <span className="muted small"> {pctOf(v.lo)} to {pctOf(v.hi)}, {v.num}/{v.den}</span>
    </>
  );
}

// Risk-coverage curve on Hard validation ledgers: each point is one threshold, run through the whole pipeline.
function CurveBlock() {
  const cv = v2.curve as unknown as { chosen: number | null; rule: string; points: { t: number; precision: number | null; lo: number | null; coverage: number; wrong: number }[] };
  const cal = (v2 as unknown as { calibration?: { ece: number; proposals: number } }).calibration;
  const pts = cv.points.filter((q) => q.precision != null);
  const W = 640, H = 260, L = 56, R = 16, T = 14, B = 40;
  const xmin = 0, xmax = 0.7, ymin = 0.95, ymax = 1.0;
  const X = (c: number) => L + ((c - xmin) / (xmax - xmin)) * (W - L - R);
  const Y = (p: number) => T + (1 - (Math.max(ymin, p) - ymin) / (ymax - ymin)) * (H - T - B);
  const path = pts.map((q, i) => `${i ? "L" : "M"}${X(q.coverage).toFixed(1)},${Y(q.precision!).toFixed(1)}`).join(" ");
  const chosen = pts.find((q) => q.t === cv.chosen);
  return (
    <>
      <h3>Choosing how sure is sure enough (Hard, validation)</h3>
      <p className="hint">
        Each point is one threshold, run through the whole pipeline: higher bars match fewer payments automatically but get more of
        them right. The bar is the lowest one that meets the frozen targets ({cv.rule}).
        {chosen && <> Chosen: {(100 * chosen.t).toFixed(0)}%, giving {pctOf(chosen.precision)} right at {pctOf(chosen.coverage)} matched automatically.</>}
        {cal && <> The estimated chances are calibrated: on {cal.proposals.toLocaleString("en-IN")} validation proposals they are off by {pctOf(cal.ece)} on average.</>}
        {" "}All of this is on synthetic data; a real business would set its own bar in a shadow trial.
      </p>
      <div className="eval-scroll" tabIndex={0}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Auto-match precision against share matched automatically, one point per threshold"
          style={{ width: "100%", minWidth: 480, height: "auto", display: "block" }}>
          {[0.95, 0.96, 0.97, 0.98, 0.99, 1.0].map((y) => (
            <g key={y}>
              <line x1={L} x2={W - R} y1={Y(y)} y2={Y(y)} stroke="currentColor" opacity={0.12} />
              <text x={L - 6} y={Y(y) + 4} textAnchor="end" fontSize="11" fill="currentColor">{(100 * y).toFixed(0)}%</text>
            </g>
          ))}
          {[0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7].map((x) => (
            <text key={x} x={X(x)} y={H - B + 16} textAnchor="middle" fontSize="11" fill="currentColor">{(100 * x).toFixed(0)}%</text>
          ))}
          <text x={(L + W - R) / 2} y={H - 6} textAnchor="middle" fontSize="12" fill="currentColor">Matched automatically</text>
          <text x={14} y={(T + H - B) / 2} textAnchor="middle" fontSize="12" fill="currentColor" transform={`rotate(-90 14 ${(T + H - B) / 2})`}>Right</text>
          <line x1={L} x2={W - R} y1={Y(0.99)} y2={Y(0.99)} stroke="currentColor" strokeDasharray="4 4" opacity={0.6} />
          <path d={path} fill="none" stroke="currentColor" strokeWidth={2} />
          {pts.map((q) => (
            <circle key={q.t} cx={X(q.coverage)} cy={Y(q.precision!)} r={q.t === cv.chosen ? 6 : 3}
              fill={q.t === cv.chosen ? "var(--accent, currentColor)" : "currentColor"} />
          ))}
        </svg>
      </div>
    </>
  );
}

function V2Section() {
  const profiles = v2.profiles as unknown as Record<string, { ledgers: number; payments: number; systems: Record<string, Record<string, Iv>> }>;
  const checks = v2.gen_check as unknown as Record<string, { generated: number; real: number; tolerance: number; ok: boolean }>;
  const stress = v2.stress as unknown as Record<string, { level: string; precision: number | null; coverage: number }[]>;
  return (
    <section className="card" aria-labelledby="t-v2">
      <h2 id="t-v2">New ledgers shaped by real bank statements (v2, validation)</h2>
      <p className="muted">
        Generator v2 rewrites the bank side of each ledger to match real statements: narrations cut at the bank&apos;s
        32-character field, payers shown as 3 to 13 characters, 13 to 16 character references. These settings come
        from the training accounts of one real statement set; the channel mix is still assumed. Each tier has 10
        validation ledgers. Ranges are 95% intervals that resample whole ledgers, not payments. Run {v2.run.slice(0, 10)}.
      </p>
      <div className="eval-tiers">
        {Object.entries(profiles).map(([prof, p]) => (
          <div key={prof} className="eval-tier">
            <h3>{V2_NAMES[prof] ?? prof} <span className="muted">({p.ledgers} ledgers, {p.payments.toLocaleString("en-IN")} payments)</span></h3>
            <div className="eval-scroll" tabIndex={0}>
              <table className="eval-table">
                <caption className="sr-only">{prof}: rules vs code pipeline on v2 validation ledgers</caption>
                <thead><tr><th scope="col">Metric</th><th scope="col" className="num">Rules</th><th scope="col" className="num">Code pipeline (v1)</th>
                  {p.systems["v2-read"] && <th scope="col" className="num">v2 payer reading</th>}
                  {p.systems["v2-scored"] && <th scope="col" className="num">v2 with learned confidence</th>}</tr></thead>
                <tbody>
                  {V2_ROWS.map(([m, label]) => (
                    <tr key={m}>
                      <th scope="row">{label}</th>
                      <td className="num"><Interval v={p.systems["v1-rules"][m]} /></td>
                      <td className="num"><Interval v={p.systems["v1-code"][m]} /></td>
                      {p.systems["v2-read"] && <td className="num"><Interval v={p.systems["v2-read"][m]} /></td>}
                      {p.systems["v2-scored"] && <td className="num"><Interval v={p.systems["v2-scored"][m]} /></td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
      <h3>Where it breaks (Hard, code pipeline, 5 ledgers per point)</h3>
      <div className="eval-scroll" tabIndex={0}>
        <table className="eval-table">
          <caption className="sr-only">Stress curves: one setting changed at a time</caption>
          <thead><tr><th scope="col">Setting</th><th scope="col">Levels: auto precision / matched automatically</th></tr></thead>
          <tbody>
            {Object.entries(stress).map(([knob, pts]) => (
              <tr key={knob}>
                <th scope="row">{KNOB_TEXT[knob] ?? knob}</th>
                <td>{pts.map((x) => `${x.level}: ${pctOf(x.precision)} / ${pctOf(x.coverage)}`).join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="hint">
        Generator check against the real training accounts:{" "}
        {Object.entries(checks).map(([k, c]) => `${k.replace(/_/g, " ")} ${c.generated} vs ${c.real}`).join("; ")}.{" "}
        {Object.values(checks).every((c) => c.ok) ? "All within tolerance." : "Some outside tolerance."}
      </p>
      {"curve" in v2 && v2.curve && <CurveBlock />}
      {"reading" in v2 && v2.reading && (() => {
        const r = v2.reading as unknown as Record<string, number>;
        return (
          <>
            <h3>Reading who paid</h3>
            <p className="hint">
              On Hard validation ledgers ({r.hard_payments.toLocaleString("en-IN")} customer payments) the right customer comes first for{" "}
              {pctOf(r.top1_v2)} of payments with v2 reading, against {pctOf(r.top1_v1)} for v1, and the payer is settled with confidence for{" "}
              {pctOf(r.confident_v2)} against {pctOf(r.confident_v1)}; confident but wrong is {pctOf(r.confident_wrong_v2)} against {pctOf(r.confident_wrong_v1)}.
              v2 uses the UPI ID even when the bank cut it, and payer prefixes that fit exactly one customer.{" "}
              {r.real_rows != null && <>On {r.real_rows.toLocaleString("en-IN")} real validation lines that can name a payer, wrong payer reads fell from{" "}
                {pctOf(r.real_wrong_v1)} to {pctOf(r.real_wrong_v2)}, but clean reads stayed at {pctOf(r.real_clean_v2)}: these accounts write IMPS
                lines in a layout code does not read, which the model reader is meant to handle once it can run.</>}
            </p>
          </>
        );
      })()}
      {"ingest" in v2 && v2.ingest && (
        <>
          <h3>Reading files in any layout</h3>
          <p className="hint">
            {(() => {
              const g = v2.ingest as unknown as { statement_files: number; mapped_no_person: number; rows_right: number;
                xlsx_rows_right: number; matching_same: number; broken_tried: number; wrong_mappings_accepted: number;
                layouts: number; real?: { family: string; split: string; roles_right: boolean; rows: number; running_balance: number } };
              return <>
                {g.mapped_no_person} of {g.statement_files} validation statements in {g.layouts} file layouts were read with
                no person, by code, and every one gave exactly the credits of the standard file ({g.rows_right} as CSV,{" "}
                {g.xlsx_rows_right} as Excel); matching on them was unchanged in {g.matching_same}. Of {g.broken_tried} deliberately
                wrong mappings (credit and debit swapped, columns shifted, day and month flipped), {g.wrong_mappings_accepted} were
                accepted. {g.real && <>The one real statement set ({g.real.rows.toLocaleString("en-IN")} rows, a training family,
                so not unseen) was read with the right columns and a running balance that holds on {Math.round(100 * g.real.running_balance)}% of rows. </>}
                The layouts are synthetic and written by the author; unseen real banks are still to be tested.
              </>;
            })()}
          </p>
        </>
      )}
      <h3>Targets for the final test ({v2.criteria.status === "frozen" ? "frozen" : "draft, not yet frozen"})</h3>
      <ul className="hint">
        {(v2.criteria.targets as unknown as Target[]).map((t) => (
          <li key={t.id}>{t.metric.replace(/_/g, " ")}{t.profile ? ` (${t.profile})` : ""}: {t.op}{" "}
            {t.delta != null ? `v1 plus ${Math.round(t.delta * 100)} points` : String(t.value)}</li>
        ))}
      </ul>
    </section>
  );
}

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
      <SiteHeader current="eval" />

      <main className="wrap eval" id="main" tabIndex={-1}>
        <section className="eval-hero eval-intro">
          <h1>Accuracy on validation data</h1>
          <p>
            Scored on 5 validation seeds per difficulty tier, about 3,000 payments in all, that were never used for
            tuning. A separate test set is kept locked for one final run. The number that matters most is{" "}
            <b>auto precision</b>, because an auto match is applied without a person looking. Everything uncertain
            should land in review with the right answer in the top 3.
          </p>
          <p>
            On the Hard tier, 97.8% of automatic matches are correct and 51.2% of payments are matched automatically,
            against 38.1% for spreadsheet-style rules. On Typical, 98.8% end up with the right invoice, against 69.4% for
            rules. The AI step, run on an earlier version of the same data, lifted Hard-tier coverage from 53.6% to 60.3%
            and precision to 98.4%, with about 550 tokens a call.
          </p>
          <p className="eval-caveat">
            <b>Caveat:</b> synthetic data designed by the author, small N. Real bank data will behave differently. Since
            17 December 2026 the bank lines copy three details of real statements, including narrations cut off at 25 to
            35 characters, which made the data harder. Code and learning results run on 17 December 2026; the AI step on
            30 November 2026.
          </p>
        </section>

        <V2Section />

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
                <h3>{t.name} <span className="muted">({t.n.toLocaleString("en-IN")} payments)</span></h3>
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
            On Typical and Hard the pipeline auto-matches far more for a small rise in wrong autos (0.2 points). Every
            trap payment (identical amounts open on two invoices) goes to review instead of being guessed.
          </p>
        </section>

        <section className="card" aria-labelledby="t-llm">
          <h2 id="t-llm">The AI step: code only vs code plus model</h2>
          <p className="muted">
            Hard tier, seeds 4 to 8 with the earlier bank lines (30 November 2026, not yet re-run on the current ones),
            Groq <code>gpt-oss-20b</code>, temperature 0. The model is called only for the 15% of payments where code is
            unsure, and only to name the payer or rank options code already built.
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
            <b> first half</b> of each validation statement. Only the <b>second half</b> is scored.
          </p>
          <div className="eval-scroll" tabIndex={0}>
            <table className="eval-table">
              <caption className="sr-only">Hard tier, second half of each statement, with and without learned payer names</caption>
              <thead><tr><th scope="col">Hard tier, second halves (821 payments)</th><th scope="col" className="num">No learning</th><th scope="col" className="num">With learned names</th></tr></thead>
              <tbody>
                <tr><th scope="row">Auto matches</th><td className="num">402</td><td className="num"><b>413</b></td></tr>
                <tr><th scope="row">Auto coverage</th><td className="num">49.0%</td><td className="num"><b>50.3%</b></td></tr>
                <tr><th scope="row">Auto precision</th><td className="num">97.0%</td><td className="num"><b>97.6%</b></td></tr>
                <tr><th scope="row">Wrong autos</th><td className="num">12</td><td className="num"><b>10</b></td></tr>
              </tbody>
            </table>
          </div>
          <p className="hint">
            91 names learned across 5 seeds; 8 second-half payments were matched through one. Small but safe: coverage went up and
            wrong autos went down, because a learned name only settles who paid, and invoice amounts must still add up
            exactly. Clean and Typical tiers have almost no unclear payers, so nothing changed there. In real use the
            same customers pay every month, so names repeat far more than in a two-month synthetic statement.
          </p>
        </section>

        <section className="card" aria-labelledby="t-fail">
          <h2 id="t-fail">Where it still fails</h2>
          <p className="muted">
            Top failure categories for the code pipeline, all tiers, validation seeds. Counts are payments, from the
            17 December run. The examples are from the 30 November run of the same seeds.
          </p>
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
              A generator builds invoice books and bank statements with known answers: 3 tiers (10, 20 and 30 customers).
              Narrations mimic NEFT, RTGS, IMPS and UPI formats, with typos, owner names and sister concerns. Reference
              length, cash and card lines, and the point where banks cut a narration off were set from a public real
              statement set (CC0). Seeds 1 to 3 were used for tuning, 4 to 8 for the numbers on this page, and 9 to 13 are
              kept for a single final test that has not been run.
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
      <SiteFooter current="eval" />
    </>
  );
}
