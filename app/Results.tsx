"use client";

// Results: summary strip, filter tabs, one row per bank payment, and the review actions.
// Decisions (accept a suggestion, or reject) live only in this browser tab. Export writes them to CSV.

import { Fragment, useMemo, useState } from "react";
import type { Allocation, AnswerKey, Decision, InvoiceInfo, MatchResponse, Result, Status } from "./types";
import { rupees, sameAllocations } from "./types";

const STATUS_TEXT: Record<Status, string> = { auto: "Auto", review: "Review", unmatched: "Unmatched" };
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

type Filter = Status | "all" | "decided";

// The match a payment ends with: the engine's auto match, or what the reviewer accepted.
function finalAllocations(r: Result, d: Decision | undefined): Allocation[] {
  if (d?.kind === "reject") return [];
  if (d?.kind === "accept") return r.suggestions[d.index]?.allocations ?? [];
  return r.status === "auto" ? r.allocations : [];
}

function invoiceList(allocs: Allocation[], inv: InvoiceInfo, total: number) {
  if (!allocs.length) return <span className="muted">none</span>;
  const customer = inv[allocs[0].invoice_id]?.customer;
  const sum = allocs.reduce((s, a) => s + a.amount, 0);
  return (
    <span>
      {customer && <span className="cust">{customer}: </span>}
      {allocs.map((a) => a.invoice_id).join(", ")}
      {sum !== total && <span className="muted"> ({rupees(sum)} applied)</span>}
    </span>
  );
}

export default function Results({ data, answers, label }: { data: MatchResponse; answers: AnswerKey | null; label: string }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [open, setOpen] = useState<string | null>(null);
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const { results, invoices, summary, llm } = data;

  const decide = (id: string, d: Decision | null) =>
    setDecisions((prev) => {
      const next = { ...prev };
      if (d) next[id] = d;
      else delete next[id];
      return next;
    });

  const shown = useMemo(
    () =>
      results.filter((r) =>
        filter === "all" ? true : filter === "decided" ? decisions[r.payment_id] : r.status === filter
      ),
    [results, filter, decisions]
  );

  // Only for the samples: how many auto matches agree with the answer key.
  const keyCheck = useMemo(() => {
    if (!answers) return null;
    const autos = results.filter((r) => r.status === "auto");
    const right = autos.filter((r) => answers[r.payment_id] && sameAllocations(r.allocations, answers[r.payment_id].allocations));
    return { right: right.length, total: autos.length };
  }, [results, answers]);

  const reviewLeft = results.filter((r) => r.status === "review" && !decisions[r.payment_id]).length;

  function exportCsv() {
    const rows = [["payment_id", "date", "payment_amount", "engine_status", "decision", "invoice_id", "allocated_amount", "reason"]];
    for (const r of results) {
      const d = decisions[r.payment_id];
      const decision = d ? (d.kind === "accept" ? `accepted option ${d.index + 1}` : "rejected") : r.status === "auto" ? "auto" : "open";
      const allocs = finalAllocations(r, d);
      const base = [r.payment_id, r.date, (r.amount / 100).toFixed(2), r.status, decision];
      if (!allocs.length) rows.push([...base, "", "", r.reason]);
      for (const a of allocs) rows.push([...base, a.invoice_id, (a.amount / 100).toFixed(2), r.reason]);
    }
    const csv = rows.map((row) => row.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "matches.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="card">
      <div className="results-head">
        <h2>2. Results <span className="muted">{label}, {results.length} payments</span></h2>
        <button onClick={exportCsv}>Export CSV</button>
      </div>

      <div className="strip">
        {(["auto", "review", "unmatched"] as Status[]).map((s) => (
          <button key={s} className={`stat ${s} ${filter === s ? "on" : ""}`} onClick={() => setFilter(filter === s ? "all" : s)}>
            <b>{summary[s]}</b>
            <span>{STATUS_TEXT[s]}</span>
          </button>
        ))}
        {keyCheck && (
          <div className="stat key">
            <b>{keyCheck.right} of {keyCheck.total}</b>
            <span>auto matches agree with the answer key</span>
          </div>
        )}
      </div>

      {llm.requested && (
        <p className="hint">
          {llm.used
            ? `Model ${llm.model}: ${llm.calls} call(s) answered${llm.failures ? `, ${llm.failures} failed` : ""}.${llm.skipped ? ` ${llm.skipped} payment(s) left to code only because of the per-run cap.` : ""}`
            : llm.note}
        </p>
      )}

      <div className="tabs">
        {(["all", "auto", "review", "unmatched", "decided"] as Filter[]).map((f) => (
          <button key={f} className={filter === f ? "on" : ""} onClick={() => setFilter(f)}>
            {f === "all" ? "All" : f === "decided" ? "Decided by you" : STATUS_TEXT[f as Status]}
          </button>
        ))}
        {reviewLeft > 0 && <span className="muted">{reviewLeft} still to review</span>}
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Bank narration</th>
              <th className="num">Amount</th>
              <th>Status</th>
              <th>Matched to</th>
              <th>Why</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => {
              const d = decisions[r.payment_id];
              const isOpen = open === r.payment_id;
              const key = answers?.[r.payment_id];
              const wrongAuto = key && r.status === "auto" && !sameAllocations(r.allocations, key.allocations);
              return (
                <Fragment key={r.payment_id}>
                  <tr className={`row ${isOpen ? "open" : ""}`} onClick={() => setOpen(isOpen ? null : r.payment_id)}>
                    <td className="nowrap" data-label="Date">{r.date}</td>
                    <td className="narr" data-label="Narration">{r.narration}</td>
                    <td className="num" data-label="Amount">{rupees(r.amount)}</td>
                    <td data-label="Status">
                      <span className={`badge ${r.status}`}>{STATUS_TEXT[r.status]}</span>
                      {d && <span className={`badge decided`}>{d.kind === "accept" ? "Accepted" : "Rejected"}</span>}
                      {wrongAuto && <span className="badge wrong" title="Does not match the answer key">Key differs</span>}
                    </td>
                    <td data-label="Matched to">{invoiceList(finalAllocations(r, d), invoices, r.amount)}</td>
                    <td className="why" data-label="Why">{r.reason}</td>
                  </tr>
                  {isOpen && (
                    <tr className="detail">
                      <td colSpan={6}>
                        <Detail r={r} d={d} invoices={invoices} answer={key} onDecide={(x) => decide(r.payment_id, x)} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
        {!shown.length && <p className="muted pad">Nothing here.</p>}
      </div>
    </section>
  );
}

function Detail({ r, d, invoices, answer, onDecide }: {
  r: Result; d: Decision | undefined; invoices: InvoiceInfo;
  answer: AnswerKey[string] | undefined; onDecide: (d: Decision | null) => void;
}) {
  return (
    <div className="detail-body">
      <p className="muted">
        Payer read as <b>{r.payer || "(none)"}</b>. Decided at stage {r.stage ?? "none"}, confidence {Math.round(r.confidence * 100)}%.
        {r.llm &&
          (r.llm.ok
            ? " The model was consulted."
            : r.llm.error === "LLM call cap reached"
              ? " Model skipped (per-run cap reached), so this is the code result."
              : " The model call failed, so this is the code result.")}
      </p>

      {r.suggestions.length > 0 ? (
        <ol className="sugg">
          {r.suggestions.map((s, i) => {
            const chosen = d?.kind === "accept" && d.index === i;
            return (
              <li key={i} className={chosen ? "chosen" : ""}>
                <div>
                  <b>{KIND_TEXT[s.kind] ?? s.kind}</b>
                  {s.reason && <span className="muted"> {s.reason}</span>}
                  <ul>
                    {s.allocations.map((a) => (
                      <li key={a.invoice_id}>
                        {a.invoice_id} ({invoices[a.invoice_id]?.customer}, {invoices[a.invoice_id]?.date}): {rupees(a.amount)}
                      </li>
                    ))}
                    {!s.allocations.length && <li className="muted">No invoice. Hold the money as an advance.</li>}
                  </ul>
                </div>
                {r.status !== "auto" && (
                  <button className={chosen ? "primary" : ""} onClick={() => onDecide(chosen ? null : { kind: "accept", index: i })}>
                    {chosen ? "Accepted" : "Accept"}
                  </button>
                )}
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="muted">No suggestions.</p>
      )}

      <div className="actions">
        {d?.kind === "reject" ? (
          <button onClick={() => onDecide(null)}>Undo reject</button>
        ) : (
          <button onClick={() => onDecide({ kind: "reject" })}>
            {r.status === "auto" ? "Reject this auto match" : "Reject all, leave unmatched"}
          </button>
        )}
      </div>

      {answer && (
        <p className="answer">
          Answer key ({answer.scenario.replace(/_/g, " ")}, expected {answer.expected_status}):{" "}
          {answer.allocations.length
            ? answer.allocations.map((a) => `${a.invoice_id} ${rupees(a.amount)}`).join(", ")
            : "no invoice"}
          {answer.note && `. ${answer.note}`}
        </p>
      )}
    </div>
  );
}
