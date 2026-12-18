"use client";

// Results: headline numbers, a payments view (one row per bank credit, with the review queue) and an
// invoices view (what each invoice has received). Decisions live only in this browser tab; export writes them.

import "./results.css";
import { Fragment, useMemo, useState } from "react";
import type { ReactNode } from "react";
import type { Allocation, AnswerKey, Decision, InvoiceInfo, LearnedAlias, LlmNote, MatchResponse, Result, Status, Suggestion, Trace } from "./types";
import { STATUS_TEXT, aliasKey, downloadCsv, humanDate, inr, inrWhole, rupees, sameAllocations, toPaise } from "./types";

const KIND_TEXT: Record<string, string> = {
  reference: "Invoice named in narration",
  exact_amount: "Same amount",
  single: "Single invoice",
  lump_sum: "One payment, several invoices",
  deduction: "Short pay (deduction)",
  bank_charges: "Short by bank charges",
  partial: "Part payment",
  overpayment: "Overpayment",
  advance: "Advance (no invoice yet)",
  unresolved_payer: "Payer unclear",
  llm_payer: "Payer picked by model",
};
const STAGE_TEXT: Record<number, string> = {
  0: "screening for refunds, interest and other non-payments",
  1: "invoice number in the bank reference",
  2: "payer name and exact amount",
  3: "invoice combinations and short pays",
  4: "the AI step",
};
const JOB_TEXT: Record<string, string> = {
  payer_resolution: "Who sent this payment?",
  tie_break: "Which of the code's options is most likely?",
};
const VERDICT_TEXT: Record<string, string> = {
  auto: "Named the payer. Code then found exactly one invoice set for that customer, so it was applied.",
  picked: "Named the payer. Options for that customer are moved to the top, still for you to confirm.",
  reranked: "Re-ordered the code's options. Still for you to confirm.",
  kept: "Agreed with the code's first option. Still for you to confirm.",
  unsure: "Could not tell. The code's order is kept.",
};
const PAGE = 60;

type Filter = Status | "all" | "decided" | "ai" | "learned";
type Sort = "date" | "amount" | "confidence";
type InvFilter = "all" | "open" | "part" | "paid";

// The match a payment ends with: the engine's auto match, or what the reviewer accepted.
function finalAllocations(r: Result, d: Decision | undefined): Allocation[] {
  if (d?.kind === "reject") return [];
  if (d?.kind === "accept") return r.suggestions[d.index]?.allocations ?? [];
  return r.status === "auto" ? r.allocations : [];
}

function sum(allocs: Allocation[]) {
  return allocs.reduce((s, a) => s + a.amount, 0);
}

function Meter({ value, status }: { value: number; status: Status }) {
  const pct = Math.round(value * 100);
  return (
    <span className="meter" title={`Confidence ${pct}%`}>
      <span className="meter-track" aria-hidden="true"><span className={`meter-fill ${status}`} style={{ width: `${pct}%` }} /></span>
      <span className="meter-num">{pct}%</span>
    </span>
  );
}

// The customer an accepted option points at, with a name, so it can be remembered as a payer alias.
function customerOf(s: Suggestion | undefined, invoices: InvoiceInfo): { id: string; name: string } | null {
  if (!s?.customer_id || !s.allocations.length) return null;
  const name = invoices[s.allocations[0].invoice_id]?.customer;
  return name ? { id: s.customer_id, name } : null;
}

// Bank references are long runs like "NEFT-IYER PHARMA/INV1014". Allow line breaks only after
// separators so a name is never split mid-word.
function breakable(text: string): ReactNode[] {
  return text.split(/([-/_ ])/).map((part, i) => (
    <Fragment key={i}>{part}{i % 2 === 1 ? <wbr /> : null}</Fragment>
  ));
}

// The customer a row points at, for its main line: the applied invoices' customer, a learned payer,
// or the customer of the most likely suggestion. Null when no customer is known, so the raw payer shows.
function customerName(r: Result, fin: Allocation[], invoices: InvoiceInfo): string | null {
  if (fin.length) {
    const name = invoices[fin[0].invoice_id]?.customer;
    if (name) return name;
  }
  if (r.alias?.customer_name) return r.alias.customer_name;
  // A suggestion's customer stands in only when the payer name itself points at that customer;
  // otherwise the row would present a guess (e.g. another customer's invoices that add up) as the payer.
  const top = r.suggestions[0];
  if (top?.customer_id && r.payer_confident !== false && r.customer_id === top.customer_id)
    return customerOf(top, invoices)?.name ?? null;
  return null;
}

function invoiceIds(s: Suggestion): string {
  return s.allocations.map((a) => a.invoice_id).join(" + ");
}

export default function Results({ data, answers, label, setAliases, newLearned, onRerun }: {
  data: MatchResponse; answers: AnswerKey | null; label: string;
  setAliases: (f: (prev: LearnedAlias[]) => LearnedAlias[]) => void;
  newLearned: number; onRerun: () => void;
}) {
  const [view, setView] = useState<"payments" | "invoices">("payments");
  const [filter, setFilter] = useState<Filter>(data.summary.review > 0 ? "review" : "all");
  const [sort, setSort] = useState<Sort>("date");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [open, setOpen] = useState<string | null>(null);
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [invFilter, setInvFilter] = useState<InvFilter>("open");
  const [learnNote, setLearnNote] = useState("");
  const { results, invoices, summary, llm } = data;
  const byId = useMemo(() => new Map(results.map((r) => [r.payment_id, r])), [results]);

  const setDecision = (id: string, d: Decision | null) =>
    setDecisions((prev) => {
      const next = { ...prev };
      if (d) next[id] = d;
      else delete next[id];
      return next;
    });

  // One reviewer decision. Accepting an option for a payment whose payer the code could not place teaches
  // the matcher that payer name. Undo, reject or a different choice forgets what this payment taught.
  // Bulk accepts do not teach: only choices a person looked at should change future runs.
  const decide = (id: string, d: Decision | null) => {
    setDecision(id, d);
    const r = byId.get(id);
    if (!r) return;
    const cust = d?.kind === "accept" ? customerOf(r.suggestions[d.index], invoices) : null;
    const teach = cust && r.status === "review" && r.payer && r.payer_confident === false && !r.alias;
    setAliases((prev) => {
      const rest = prev.filter((a) => a.from_payment !== `${label}:${id}`);
      if (!teach || !cust) return rest;
      const key = aliasKey(r.payer);
      return [...rest.filter((a) => aliasKey(a.payer) !== key),
        { payer: r.payer, customer_id: cust.id, customer_name: cust.name, learned_at: new Date().toISOString(), from_payment: `${label}:${id}` }];
    });
    setLearnNote(teach && cust ? `Learned: payer "${r.payer}" pays for ${cust.name}. Run again to apply it.` : "");
  };

  // ---- Totals for the headline strip -------------------------------------------------------------
  const totals = useMemo(() => {
    const amt = { auto: 0, review: 0, unmatched: 0 } as Record<Status, number>;
    let applied = 0, accepted = 0, rejected = 0, decidedReview = 0;
    for (const r of results) {
      amt[r.status] += r.amount;
      const d = decisions[r.payment_id];
      const fin = sum(finalAllocations(r, d));
      applied += fin;
      if (d?.kind === "accept") accepted += fin;
      if (d?.kind === "reject" && r.status === "auto") rejected += r.amount;
      if (r.status === "review" && d) decidedReview += 1;
    }
    const all = amt.auto + amt.review + amt.unmatched;
    return { amt, all, applied, accepted, rejected, decidedReview };
  }, [results, decisions]);

  // ---- Invoice ledger: what each invoice has received from final allocations ----------------------
  const ledger = useMemo(() => {
    const rows = Object.entries(invoices).map(([id, v]) => ({
      id, customer: v.customer, date: v.date, amount: toPaise(v.amount), applied: 0, payments: [] as string[],
    }));
    const byId = new Map(rows.map((r) => [r.id, r]));
    for (const r of results) {
      for (const a of finalAllocations(r, decisions[r.payment_id])) {
        const row = byId.get(a.invoice_id);
        if (!row) continue;
        row.applied += a.amount;
        row.payments.push(r.payment_id);
      }
    }
    const state = (x: (typeof rows)[number]): InvFilter =>
      x.applied === 0 ? "open" : x.applied >= x.amount ? "paid" : "part";
    const counts = { all: rows.length, open: 0, part: 0, paid: 0 } as Record<InvFilter, number>;
    let outstanding = 0;
    for (const x of rows) {
      counts[state(x)] += 1;
      outstanding += Math.max(0, x.amount - x.applied);
    }
    return { rows, state, counts, outstanding };
  }, [invoices, results, decisions]);

  // ---- Answer key check (samples only) -------------------------------------------------------------
  const keyCheck = useMemo(() => {
    if (!answers) return null;
    const autos = results.filter((r) => r.status === "auto");
    const right = autos.filter((r) => answers[r.payment_id] && sameAllocations(r.allocations, answers[r.payment_id].allocations));
    return { right: right.length, total: autos.length };
  }, [results, answers]);

  // ---- Payments list: filter, search, sort ---------------------------------------------------------
  const aiCount = results.filter((r) => r.llm?.ok).length;
  const learnedCount = results.filter((r) => r.alias).length;
  const counts: Record<Filter, number> = {
    all: results.length, auto: summary.auto, review: summary.review, unmatched: summary.unmatched,
    decided: Object.keys(decisions).length, ai: aiCount, learned: learnedCount,
  };
  const aiAuto = results.filter((r) => r.llm?.verdict === "auto").length;
  const q = query.trim().toLowerCase();
  const shown = useMemo(() => {
    const list = results.filter((r) => {
      if (filter === "decided" ? !decisions[r.payment_id]
        : filter === "ai" ? !r.llm?.ok
        : filter === "learned" ? !r.alias
        : filter !== "all" && r.status !== filter) return false;
      if (!q) return true;
      const hay = [r.payment_id, r.narration, r.payer, rupees(r.amount), String(r.amount / 100),
        ...r.allocations.map((a) => a.invoice_id), ...r.suggestions.flatMap((s) => s.allocations.map((a) => a.invoice_id)),
        ...r.suggestions.flatMap((s) => s.allocations.map((a) => invoices[a.invoice_id]?.customer ?? ""))].join(" ").toLowerCase();
      return hay.includes(q);
    });
    if (sort === "amount") list.sort((a, b) => b.amount - a.amount);
    else if (sort === "confidence") list.sort((a, b) => a.confidence - b.confidence);
    return list;
  }, [results, filter, decisions, q, sort, invoices]);

  // Bulk accept only covers payments where code found exactly one option, never a choice between several.
  const singleOpenShown = shown.filter((r) => r.status === "review" && !decisions[r.payment_id] && r.suggestions.length === 1);
  const reviewLeft = summary.review - totals.decidedReview;
  const showResult = filter !== "auto" && filter !== "review" && filter !== "unmatched";
  const cols = showResult ? 6 : 5;

  function acceptSingleForShown() {
    setDecisions((prev) => {
      const next = { ...prev };
      for (const r of singleOpenShown) next[r.payment_id] = { kind: "accept", index: 0 };
      return next;
    });
  }

  // ---- Exports ------------------------------------------------------------------------------------
  function exportMatches() {
    const rows: (string | number)[][] = [["payment_id", "date", "narration", "payment_amount", "engine_status", "confidence", "decision", "invoice_id", "customer", "allocated_amount", "reason"]];
    for (const r of results) {
      const d = decisions[r.payment_id];
      const decision = d ? (d.kind === "accept" ? `accepted option ${d.index + 1}` : "rejected") : r.status === "auto" ? "auto" : "open";
      const allocs = finalAllocations(r, d);
      const base = [r.payment_id, r.date, r.narration, (r.amount / 100).toFixed(2), r.status, r.confidence.toFixed(2), decision];
      if (!allocs.length) rows.push([...base, "", "", "", r.reason]);
      for (const a of allocs) rows.push([...base, a.invoice_id, invoices[a.invoice_id]?.customer ?? "", (a.amount / 100).toFixed(2), r.reason]);
    }
    downloadCsv("matches.csv", rows);
  }

  function exportInvoices() {
    const rows: (string | number)[][] = [["invoice_id", "customer", "invoice_date", "invoice_amount", "applied", "outstanding", "status", "payments"]];
    for (const x of ledger.rows) {
      rows.push([x.id, x.customer, x.date, (x.amount / 100).toFixed(2), (x.applied / 100).toFixed(2),
        (Math.max(0, x.amount - x.applied) / 100).toFixed(2), ledger.state(x), x.payments.join(" ")]);
    }
    downloadCsv("invoices.csv", rows);
  }


  const step = reviewLeft > 0 ? 3 : 4;
  const FILTER_HELP: Partial<Record<Filter, string>> = {
    review: "Open a payment to see the suggestions and why. Accept the right one, or reject them all. Nothing here is applied until you decide.",
    auto: "Applied without a person: the payer is clear and the amounts add up exactly. Open one to check it, or reject it.",
    unmatched: "Refunds, interest and other credits with no invoice behind them, or payments no invoice fits. Nothing is applied.",
    decided: "Your accepts and rejects in this tab. They are kept only until you close it, so download before you leave.",
    ai: "Payments where the AI step was asked. Each shows the model's answer and reasoning next to the code's options.",
    learned: "Payments placed using a payer name you confirmed on an earlier run. Amounts were still checked by code.",
  };

  return (
    <section className="results" aria-labelledby="results-title">
      <nav className="stepline" aria-label="Progress">
        <span className="stepline-bar" aria-hidden="true">
          {[1, 2, 3, 4].map((n) => <i key={n} className={n < step ? "done" : n === step ? "now" : ""} />)}
        </span>
        <span>
          Step {step} of 4: <b>{step === 3 ? "Check" : "Download"}</b>
          {reviewLeft > 0 && <>, <span className="step-n">{reviewLeft} left</span></>}
        </span>
      </nav>

      <div className="results-head">
        <h1 id="results-title" tabIndex={-1}>
          {summary.auto} of {results.length} payments matched.{" "}
          {summary.review > 0 ? <span className="hl">{summary.review} need your check.</span> : "Nothing needs your check."}
        </h1>
        <p className="muted">
          {summary.unmatched} had no invoice to match. {ledger.counts.paid} of {ledger.counts.all} invoices are now paid in full,{" "}
          {inrWhole(ledger.outstanding)} is still due. Took {data.seconds}s.
          {data.run_log && (
            <span className="small" title={`Run log head ${data.run_log.head}`}>
              {" "}Engine {data.engine}; {data.run_log.events} logged steps, chain {data.run_log.verified ? "verified" : "BROKEN"}.
            </span>
          )}
          {data.scorer && (
            <span className="small">
              {" "}Auto matches need an estimated {(100 * data.scorer.threshold).toFixed(0)}% chance of being right (a bar set on {data.scorer.set_on}).
            </span>
          )}
          {data.ingest && (
            <span className="small">
              {" "}Files read: {(["statement", "invoices"] as const).map((k) => {
                const g = data.ingest![k];
                return g ? `${k === "statement" ? "statement" : "invoices"} ${READ_BY[g.mapping.source] ?? g.mapping.source}, ${g.rows_read} rows${g.strength === "strong" ? CHECK_TEXT(g.checks) : ""}` : "";
              }).filter(Boolean).join("; ")}.
            </span>
          )}
          {keyCheck && <> Against the sample&apos;s answer key, <b>{keyCheck.right} of {keyCheck.total}</b> automatic matches are correct.</>}
        </p>
      </div>

      {llm.requested && (
        <div className="note ai-note">
          <span>
            {llm.used ? (
              <>
                <b>AI step on</b> ({llm.model}). {llm.calls} question{llm.calls === 1 ? "" : "s"} answered
                {llm.replayed ? ` (${llm.replayed} from recorded answers, no model call)` : ""}
                {llm.failures ? `, ${llm.failures} failed` : ""}: {aiAuto} payment{aiAuto === 1 ? "" : "s"} matched after code
                re-checked the amounts, {aiCount - aiAuto} re-ordered for your check.
                {llm.skipped ? ` ${llm.skipped} more could have used it but stayed code-only (limit of ${llm.cap ?? "a few"} per run).` : ""}
              </>
            ) : llm.note}
          </span>
          {aiCount > 0 && (
            <button className="mini" onClick={() => { setView("payments"); setFilter("ai"); setLimit(PAGE); }}>Show the {aiCount} AI answers</button>
          )}
        </div>
      )}

      {(learnedCount > 0 || newLearned > 0 || learnNote) && (
        <div className="note learn-note">
          <span aria-live="polite">
            {learnNote || (learnedCount > 0
              ? `${learnedCount} payment${learnedCount === 1 ? "" : "s"} placed using payer names you confirmed before. Amounts were still checked to the paisa.`
              : "")}
            {newLearned > 0 && !learnNote && ` You taught ${newLearned} new payer name${newLearned === 1 ? "" : "s"} since this run.`}
          </span>
          <span className="learn-btns">
            {learnedCount > 0 && <button className="mini" onClick={() => { setView("payments"); setFilter("learned"); setLimit(PAGE); }}>Show them</button>}
            {newLearned > 0 && <button className="mini primary" onClick={onRerun}>Run again with {newLearned} new name{newLearned === 1 ? "" : "s"}</button>}
          </span>
        </div>
      )}

      <div className="viewswitch" role="group" aria-label="View">
        <button aria-pressed={view === "payments"} className={view === "payments" ? "on" : ""} onClick={() => setView("payments")}>
          Bank payments <span className="count">{results.length}</span>
        </button>
        <button aria-pressed={view === "invoices"} className={view === "invoices" ? "on" : ""} onClick={() => setView("invoices")}>
          Invoices <span className="count">{ledger.counts.all}</span>
        </button>
      </div>

      <h2 className="sr-only">{view === "payments" ? "Bank payments" : "Invoices"}</h2>
      {view === "payments" ? (
        <>
          <div className="toolbar">
            <div className="tabs" role="group" aria-label="Show payments">
              {(["review", "auto", "unmatched", "all", "decided", "ai", "learned"] as Filter[])
                .filter((f) => (f !== "ai" && f !== "learned" && f !== "decided") || counts[f] > 0 || filter === f).map((f) => (
                <button key={f} className={`${filter === f ? "on" : ""} f-${f}`} aria-pressed={filter === f} onClick={() => { setFilter(f); setLimit(PAGE); }}>
                  {f !== "all" && f !== "decided" && f !== "ai" && f !== "learned" && <i className={`dot ${f}`} aria-hidden="true" />}
                  {f === "all" ? "All" : f === "decided" ? "Decided by you" : f === "ai" ? "AI answers" : f === "learned" ? "Learned payers" : STATUS_TEXT[f as Status]}
                  <span className="count">{counts[f]}</span>
                </button>
              ))}
            </div>
            <div className="tools">
              <input
                type="search"
                placeholder="Search payer, invoice or amount"
                value={query}
                onChange={(e) => { setQuery(e.target.value); setLimit(PAGE); }}
                aria-label="Search payments"
              />
              <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort payments">
                <option value="date">Oldest first</option>
                <option value="amount">Largest first</option>
                <option value="confidence">Least sure first</option>
              </select>
            </div>
          </div>
          {FILTER_HELP[filter] && <p className="filter-help">{FILTER_HELP[filter]}</p>}

          {counts.decided > 0 && (
            <div className="bulk subtle">
              <span>You have decided {counts.decided} payment{counts.decided > 1 ? "s" : ""}. Decisions are kept in this tab only until you download.</span>
              <button onClick={() => setDecisions({})}>Undo all</button>
            </div>
          )}

          <div className="table-wrap">
            <table className="pay-table">
              <caption className="sr-only">Bank payments. Use the button at the start of a row to show its details and suggestions.</caption>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Payment</th>
                  <th scope="col" className="num">Amount</th>
                  {showResult && <th scope="col">Result</th>}
                  <th scope="col">Invoice</th>
                  <th scope="col">Why</th>
                </tr>
              </thead>
              <tbody>
                {shown.slice(0, limit).map((r) => {
                  const d = decisions[r.payment_id];
                  const isOpen = open === r.payment_id;
                  const key = answers?.[r.payment_id];
                  const wrongAuto = key && r.status === "auto" && !sameAllocations(r.allocations, key.allocations);
                  const fin = finalAllocations(r, d);
                  const toggle = () => setOpen(isOpen ? null : r.payment_id);
                  const cust = customerName(r, fin, invoices);
                  const top = r.suggestions[0];
                  const flags = (
                    <>
                      {d && <span className={`badge decided ${d.kind}`}>{d.kind === "accept" ? "You accepted" : "You rejected"}</span>}
                      {wrongAuto && <span className="badge wrong" title="The sample's answer key says otherwise">Answer key differs</span>}
                      {r.llm?.ok && <span className="badge ai" title="The AI step was consulted on this payment">AI</span>}
                      {r.alias && <span className="badge learned" title={`Payer name learned from your review: ${r.alias.customer_name}`}>Learned</span>}
                    </>
                  );
                  const hasFlags = Boolean(d || wrongAuto || r.llm?.ok || r.alias);
                  return (
                    <Fragment key={r.payment_id}>
                      <tr className={`row ${r.status} ${isOpen ? "open" : ""}`} onClick={toggle}>
                        <td className="nowrap pc-date">
                          <button
                            className="rowtoggle"
                            aria-expanded={isOpen}
                            aria-controls={`detail-${r.payment_id}`}
                            aria-label={`Details for ${r.payment_id}`}
                            onClick={(e) => { e.stopPropagation(); toggle(); }}
                          >
                            <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5l4.5 4.5L6 12.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
                          </button>
                          <time dateTime={r.date}>{humanDate(r.date)}</time>
                        </td>
                        <td className="narr">
                          <span className="payer" title={cust && r.payer ? `Bank payer: ${r.payer}` : undefined}>{cust ?? (r.payer || "Unknown payer")}</span>
                          <code>{breakable(r.narration)}</code>
                        </td>
                        <td className="num amt pc-amt">{inr(r.amount)}</td>
                        {showResult && (
                          <td className="pc-res">
                            <span className={`badge ${r.status}`}>{STATUS_TEXT[r.status]}</span>
                            {flags}
                          </td>
                        )}
                        <td className="pc-inv">
                          {fin.length ? (
                            <InvoiceChips allocs={fin} invoices={invoices} total={r.amount} showCustomer={!cust} />
                          ) : r.status === "review" && !d && top ? (
                            <span className="pending">
                              <span className="sugg-ids">{invoiceIds(top) || "Advance, no invoice"}</span>
                              {r.suggestions.length > 1 && <span className="muted small more-n">+{r.suggestions.length - 1} more</span>}
                              <button
                                className="quiet-accept"
                                onClick={(e) => { e.stopPropagation(); decide(r.payment_id, { kind: "accept", index: 0 }); }}
                                aria-label={`Accept ${invoiceIds(top) || "advance"} for payment ${r.payment_id}`}
                              >
                                Accept
                              </button>
                            </span>
                          ) : (
                            <span className="muted">None</span>
                          )}
                          {!showResult && hasFlags && <span className="row-flags">{flags}</span>}
                        </td>
                        <td className="why pc-why">{r.reason}</td>
                      </tr>
                      {isOpen && (
                        <tr className="detail" id={`detail-${r.payment_id}`}>
                          <td colSpan={cols}>
                            <Detail r={r} d={d} invoices={invoices} answer={key} onDecide={(x) => decide(r.payment_id, x)} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
            {!shown.length && (
              <div className="empty-list">
                <b>No payments match</b>
                <span className="muted">
                  {q ? `Nothing found for "${query}".` : filter === "decided" ? "You have not accepted or rejected anything yet." : "This group is empty."}
                </span>
                {(q || filter !== "all") && <button onClick={() => { setQuery(""); setFilter("all"); }}>Show all payments</button>}
              </div>
            )}
          </div>
          {shown.length > limit && (
            <div className="more">
              <span className="muted">Showing {limit} of {shown.length}</span>
              <button onClick={() => setLimit(limit + PAGE * 2)}>Show more</button>
              <button onClick={() => setLimit(shown.length)}>Show all</button>
            </div>
          )}
          {singleOpenShown.length > 0 && (filter === "review" || filter === "all") && (
            <div className="bulk-foot">
              <span>
                {singleOpenShown.length === 1 ? "One payment in this list has" : `${singleOpenShown.length} payments in this list have`} only
                one possible invoice match. Payments with several options stay for you to choose. You can undo each one.
              </span>
              <button className="mini" onClick={acceptSingleForShown}>
                Accept the {singleOpenShown.length} payment{singleOpenShown.length === 1 ? " that has" : "s that have"} only one suggestion
              </button>
            </div>
          )}
        </>
      ) : (
        <InvoicesView ledger={ledger} filter={invFilter} setFilter={setInvFilter}
          onPayment={(id) => { setView("payments"); setFilter("all"); setQuery(id); setOpen(id); }} />
      )}

      <div className="download">
        <div>
          <h2>Download</h2>
          <p className="muted">
            Matches, including your decisions, for your accounting system. Unpaid invoices, to chase.
            {reviewLeft > 0 ? ` ${reviewLeft} payment${reviewLeft === 1 ? "" : "s"} still need${reviewLeft === 1 ? "s" : ""} your check and will show as open.` : ""}
          </p>
        </div>
        <div className="export">
          <button className="primary" onClick={exportMatches}>Matches CSV</button>
          <button onClick={exportInvoices}>Invoices CSV</button>
        </div>
      </div>
    </section>
  );
}

function InvoiceChips({ allocs, invoices, total, showCustomer = true }: {
  allocs: Allocation[]; invoices: InvoiceInfo; total: number; showCustomer?: boolean;
}) {
  const customer = invoices[allocs[0].invoice_id]?.customer;
  const applied = sum(allocs);
  return (
    <span className="chips">
      {showCustomer && customer && <span className="cust">{customer}</span>}
      <span>
        {allocs.map((a) => <span key={a.invoice_id} className="chip">{a.invoice_id}</span>)}
      </span>
      {applied !== total && <span className="muted small">{inr(applied)} applied, {inr(total - applied)} left over</span>}
    </span>
  );
}

function Detail({ r, d, invoices, answer, onDecide }: {
  r: Result; d: Decision | undefined; invoices: InvoiceInfo;
  answer: AnswerKey[string] | undefined; onDecide: (d: Decision | null) => void;
}) {
  const llmNote = r.llm && !r.llm.ok
    ? r.llm.error === "LLM call cap reached"
      ? "The AI step was skipped here (per-run cap reached), so this is the code result."
      : "The AI call failed, so this is the code result."
    : null;
  return (
    <div className="detail-body">
      <div className="bankline">
        <h3>The bank line</h3>
        <dl>
          <dt>Payment</dt><dd>{r.payment_id}{r.channel && r.channel !== "OTHER" ? ` via ${r.channel}` : ""}</dd>
          <dt>Date</dt><dd>{humanDate(r.date)}</dd>
          <dt>Amount</dt><dd className="amt">{inr(r.amount)}</dd>
          <dt>Payer read as</dt><dd>{r.payer_read?.text || r.payer || "(none)"}{r.payer_confident === false && <span className="muted"> (not sure)</span>}
            {r.payer_read && <span className="muted small"> {READ_SOURCE[r.payer_read.source] ?? ""}{RESOLVED_BY[r.payer_read.resolved_by] ? `; ${RESOLVED_BY[r.payer_read.resolved_by]}` : ""}</span>}</dd>
          {r.refs && r.refs.length > 0 && (<><dt>References</dt><dd>{r.refs.join(", ")}</dd></>)}
          <dt>Found by</dt><dd>{r.stage == null ? "nothing fitted" : STAGE_TEXT[r.stage] ?? `stage ${r.stage}`}</dd>
          <dt>How sure</dt><dd><Meter value={r.confidence} status={r.status} />
            {r.score && (
              <span className="muted small">
                {" "}Estimated chance the first suggestion is right: {(100 * r.score.p).toFixed(1)}%; applied automatically only at{" "}
                {(100 * r.score.threshold).toFixed(1)}% or more{r.score.eligible ? "" : ", and only when the invoices add up exactly"}.
                {r.code_status && r.code_status !== r.status && ` The code rules alone would have said "${STATUS_TEXT[r.code_status]}".`}
              </span>
            )}</dd>
        </dl>
        <code className="narr-full">{breakable(r.narration)}</code>
        <p className="reason">{r.reason}</p>
        {llmNote && <p className="muted small">{llmNote}</p>}
        {r.trace && <TracePanel t={r.trace} />}
        {r.alias && (
          <p className="learned-line small">
            <b>Learned payer.</b> You confirmed before that &ldquo;{r.alias.payer}&rdquo; pays for {r.alias.customer_name}. That only
            settled who paid; the invoice amounts were still matched by code.
          </p>
        )}
      </div>

      <div className="options">
        {r.llm?.ok && <AiDecision llm={r.llm} invoices={invoices} />}
        <h3>{r.status === "auto" ? "What was applied" : r.suggestions.length ? "Suggestions, most likely first" : "Suggestions"}</h3>
        {r.suggestions.length > 0 ? (
          <ol className="sugg">
            {r.suggestions.map((s, i) => {
              const chosen = d?.kind === "accept" && d.index === i;
              const applied = sum(s.allocations);
              return (
                <li key={i} className={chosen ? "chosen" : ""}>
                  <div className="sugg-head">
                    <span><b>{KIND_TEXT[s.kind] ?? s.kind}</b>{s.reason && <span className="muted sugg-why">{s.reason}</span>}</span>
                    {r.status !== "auto" && (
                      <button className={chosen ? "primary" : ""} aria-pressed={chosen}
                        onClick={() => onDecide(chosen ? null : { kind: "accept", index: i })}>
                        {chosen ? "Accepted" : "Accept"}
                      </button>
                    )}
                  </div>
                  {s.allocations.length ? (
                    <table className="mini-table">
                      <thead><tr><th>Invoice</th><th>Customer</th><th>Dated</th><th className="num">Invoice total</th><th className="num">Applied</th><th className="num">Gap</th></tr></thead>
                      <tbody>
                        {s.allocations.map((a) => {
                          const inv = invoices[a.invoice_id];
                          const full = inv ? toPaise(inv.amount) : a.amount;
                          const gap = full - a.amount;
                          return (
                            <tr key={a.invoice_id}>
                              <td>{a.invoice_id}</td>
                              <td>{inv?.customer ?? ""}</td>
                              <td className="nowrap">{inv ? humanDate(inv.date) : ""}</td>
                              <td className="num">{inr(full)}</td>
                              <td className="num">{inr(a.amount)}</td>
                              <td className={`num ${gap ? "gap" : "muted"}`}>{gap ? inr(gap) : "none"}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  ) : (
                    <p className="muted small">No invoice. Hold the money as an advance on account.</p>
                  )}
                  {applied !== r.amount && s.allocations.length > 0 && (
                    <p className="muted small">{inr(r.amount - applied)} of the payment is not applied by this option.</p>
                  )}
                </li>
              );
            })}
          </ol>
        ) : (
          <p className="muted">
            No invoice combination fits this credit. If it is a customer payment, find the invoice in your ledger and apply it by hand.
          </p>
        )}

        <div className="actions">
          {d?.kind === "reject" ? (
            <button onClick={() => onDecide(null)}>Undo reject</button>
          ) : d?.kind === "accept" ? (
            <button onClick={() => onDecide(null)}>Undo accept</button>
          ) : (
            <button className="danger" onClick={() => onDecide({ kind: "reject" })}>
              {r.status === "auto" ? "Reject this auto match" : r.suggestions.length ? "Reject all, leave unmatched" : "Mark as reviewed, leave unmatched"}
            </button>
          )}
        </div>

        {answer && (
          <p className="answer">
            <b>Answer key</b> ({answer.scenario.replace(/_/g, " ")}, expected {answer.expected_status}):{" "}
            {answer.allocations.length
              ? answer.allocations.map((a) => `${a.invoice_id} ${inr(a.amount)}`).join(", ")
              : "no invoice"}
            {answer.note && `. ${answer.note}`}
          </p>
        )}
      </div>
    </div>
  );
}

type Ledger = {
  rows: { id: string; customer: string; date: string; amount: number; applied: number; payments: string[] }[];
  state: (x: Ledger["rows"][number]) => InvFilter;
  counts: Record<InvFilter, number>;
  outstanding: number;
};

function InvoicesView({ ledger, filter, setFilter, onPayment }: {
  ledger: Ledger; filter: InvFilter; setFilter: (f: InvFilter) => void; onPayment: (id: string) => void;
}) {
  const [limit, setLimit] = useState(PAGE);
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const STATE_TEXT: Record<InvFilter, string> = { all: "All", open: "Open", part: "Part paid", paid: "Paid" };
  const rows = ledger.rows.filter((x) =>
    (filter === "all" || ledger.state(x) === filter) &&
    (!q || `${x.id} ${x.customer} ${(x.amount / 100).toFixed(2)} ${x.payments.join(" ")}`.toLowerCase().includes(q)));

  return (
    <>
      <div className="toolbar">
        <div className="tabs" role="group" aria-label="Filter invoices">
          {(["open", "part", "paid", "all"] as InvFilter[]).map((f) => (
            <button key={f} className={filter === f ? "on" : ""} aria-pressed={filter === f} onClick={() => { setFilter(f); setLimit(PAGE); }}>
              {STATE_TEXT[f]}<span className="count">{ledger.counts[f]}</span>
            </button>
          ))}
        </div>
        <div className="tools">
          <input type="search" placeholder="Search invoice, customer, amount" value={query}
            onChange={(e) => setQuery(e.target.value)} aria-label="Search invoices" />
        </div>
      </div>
      <p className="hint">Updates as you accept or reject. Open invoices with no payment are what to chase next.</p>
      <div className="table-wrap">
        <table>
          <caption className="sr-only">Invoices and what each has received</caption>
          <thead>
            <tr><th scope="col">Invoice</th><th scope="col">Customer</th><th scope="col">Dated</th><th scope="col" className="num">Amount</th><th scope="col" className="num">Received</th><th scope="col" className="num">Outstanding</th><th scope="col">Status</th><th scope="col">Paid by</th></tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((x) => {
              const st = ledger.state(x);
              return (
                <tr key={x.id} className="inv-row">
                  <td data-label="Invoice"><b>{x.id}</b></td>
                  <td data-label="Customer">{x.customer}</td>
                  <td className="nowrap" data-label="Dated">{humanDate(x.date)}</td>
                  <td className="num" data-label="Amount">{inr(x.amount)}</td>
                  <td className="num" data-label="Received">{x.applied ? inr(x.applied) : <span className="muted">none</span>}</td>
                  <td className="num" data-label="Outstanding">{x.amount > x.applied ? inr(x.amount - x.applied) : <span className="muted">none</span>}</td>
                  <td data-label="Result"><span className={`badge inv-${st}`}>{STATE_TEXT[st]}</span></td>
                  <td data-label="Paid by">
                    {x.payments.length ? x.payments.map((p) => (
                      <button key={p} className="linkish" onClick={() => onPayment(p)} title={`Show payment ${p}`}>{p}</button>
                    )) : <span className="muted">none</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!rows.length && (
          <div className="empty-list">
            <b>No invoices here</b>
            <span className="muted">{q ? `Nothing found for "${query}".` : filter === "open" ? "Every invoice has received money." : "This group is empty."}</span>
          </div>
        )}
      </div>
      {rows.length > limit && (
        <div className="more">
          <span className="muted">Showing {limit} of {rows.length}</span>
          <button onClick={() => setLimit(limit + PAGE * 2)}>Show more</button>
          <button onClick={() => setLimit(rows.length)}>Show all</button>
        </div>
      )}
    </>
  );
}

// Stage 4 side by side: what the code offered, in its own order, and what the model did with it.
// engine2 Phase 4: how the payer text was found, and what tied it to a customer.
const READ_SOURCE: Record<string, string> = {
  regex: "(read by code)", "regex+ft": "(read by code)", T1: "(read by the small model, found in the line)",
  cache: "(read like an earlier line of the same pattern)", none: "",
};
const RESOLVED_BY: Record<string, string> = {
  upi_prefix: "the UPI ID starts with this customer's name", payer_prefix: "only this customer's name starts with it",
  "memory:vpa": "this UPI ID paid for this customer before", "memory:payer": "this payer name paid for this customer before",
  "memory:acct": "these account digits paid for this customer before", v1: "closest customer name",
  ambiguous_prefix: "fits more than one customer", alias: "you confirmed this payer earlier",
};

// engine2 ingest: who read a file's columns, and which arithmetic check confirmed the reading.
const READ_BY: Record<string, string> = {
  canonical: "in the standard format", template: "with a layout remembered in this browser", T0: "by code",
  T1: "by the small model, checked by code", T2: "by the large model, checked by code", person: "as you mapped it",
};
function CHECK_TEXT(c: Record<string, unknown>): string {
  if (c.running_balance != null) return ", running balance checked";
  if (c.opening_closing) return ", opening and closing balance checked";
  if (c.taxable_plus_gst != null) return ", taxable + GST = total checked";
  return "";
}

// engine2: what ran for this payment, in order. Code decides; any model call is listed with its source.
function TracePanel({ t }: { t: Trace }) {
  return (
    <details className="trace small">
      <summary>Trace</summary>
      <ol>
        <li>Code: {t.code_status}{t.code_stage != null ? ` at stage ${t.code_stage}` : ""}
          {t.flagged.length > 0 && <>, flagged for {t.flagged.join(", ").replace(/_/g, " ")}</>}</li>
        {t.model_calls.map((c, i) => (
          <li key={i}>
            Model {c.tier} ({c.model}), {c.contract.replace(/_/g, " ")}:{" "}
            {c.ok
              ? <>{c.source === "replay" ? "recorded answer" : `live, ${c.latency_s}s, ${(c.prompt_tokens ?? 0) + (c.completion_tokens ?? 0)} tokens`}
                  {c.schema_ok === false && ", answer shape off (recorded, not enforced yet)"}</>
              : <>no answer ({c.error})</>}
          </li>
        ))}
        <li>{t.applied ? "Code re-checked the amounts and applied the match." : "Nothing applied; waiting for a person or not an invoice."}</li>
      </ol>
      <p className="muted">Run log steps {t.events[0]} to {t.events[1] - 1}.</p>
    </details>
  );
}

function AiDecision({ llm, invoices }: { llm: LlmNote; invoices: InvoiceInfo }) {
  const code = llm.code_suggestions ?? [];
  const first = llm.job === "tie_break" ? llm.ranking?.[0] : undefined;
  const picksCustomer = (s: Suggestion) => llm.job === "payer_resolution" && llm.customer_id && s.customer_id === llm.customer_id;
  return (
    <section className="ai-box" aria-label="AI decision">
      <div className="ai-head">
        <span className="badge ai">AI</span>
        <b>{JOB_TEXT[llm.job ?? ""] ?? "AI check"}</b>
        {llm.confidence && <span className="muted small">confidence: {llm.confidence}</span>}
      </div>
      {llm.job === "payer_resolution" && (
        <p className="ai-answer">Answer: <b>{llm.customer_name ?? "could not tell"}</b></p>
      )}
      {llm.reason && <blockquote className="ai-reason">{llm.reason}</blockquote>}
      <p className="small ai-verdict">{VERDICT_TEXT[llm.verdict ?? "unsure"]}</p>
      {code.length > 0 && (
        <>
          <h4 className="ai-sub">The code&apos;s options, in the code&apos;s order</h4>
          <ol className="ai-code">
            {code.map((s, i) => {
              const mark = i === first || picksCustomer(s);
              const cust = s.allocations[0] ? invoices[s.allocations[0].invoice_id]?.customer : undefined;
              return (
                <li key={i} className={mark ? "mark" : ""}>
                  <span>
                    {KIND_TEXT[s.kind] ?? s.kind}
                    {cust ? `, ${cust}` : ""}: {s.allocations.map((a) => a.invoice_id).join(" + ") || "no invoice"}
                  </span>
                  {mark && <span className="ai-pick">{llm.job === "tie_break" ? "AI's first choice" : "AI's customer"}</span>}
                </li>
              );
            })}
          </ol>
        </>
      )}
      <p className="muted small">The model only chooses among these. Code checks every amount before anything is applied.</p>
    </section>
  );
}
