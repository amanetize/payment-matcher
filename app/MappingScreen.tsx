"use client";

// Shown when the code could not confirm how a file's columns should be read (for example a statement with no
// balance column, so nothing proves which column is credit). The person picks a role per column; the server
// checks it again before using it, and the confirmed layout is remembered in this browser.

import { useState } from "react";
import "./results.css";
import type { FileKind, MappingAsk, PersonMapping } from "./types";

const ROLE_TEXT: Record<string, string> = {
  date: "Date", value_date: "Value date", narration: "Description", credit: "Money in (credit)",
  debit: "Money out (debit)", signed_amount: "Amount (money out is negative)", amount: "Amount (with a Dr/Cr column)",
  drcr_marker: "Dr/Cr column", amount_with_suffix: "Amount ending in Cr or Dr", balance: "Balance",
  balance_with_suffix: "Balance ending in Cr or Dr", ref: "Cheque or reference", account: "Account number",
  payment_id: "Payment id", ignore: "Not used", invoice_id: "Invoice number", customer_id: "Customer code",
  customer_name: "Customer name", invoice_date: "Invoice date", due_date: "Due date", taxable: "Taxable value", gst: "GST",
};
const FILE_TEXT: Record<FileKind, string> = { statement: "bank statement", invoices: "invoice list" };

export default function MappingScreen({ asks, busy, onConfirm, onCancel }: {
  asks: Partial<Record<FileKind, MappingAsk>>; busy: boolean;
  onConfirm: (m: Partial<Record<FileKind, PersonMapping>>) => void; onCancel: () => void;
}) {
  const kinds = Object.keys(asks) as FileKind[];
  const [roles, setRoles] = useState<Record<string, string[]>>(() =>
    Object.fromEntries(kinds.map((k) => [k, asks[k]!.mapping.columns.map((c) => c.role)])));
  const [order, setOrder] = useState<Record<string, string>>(() =>
    Object.fromEntries(kinds.map((k) => [k, asks[k]!.mapping.date_order ?? ""])));

  return (
    <section className="card mapping" aria-labelledby="map-title">
      <h2 id="map-title" tabIndex={-1}>Check how your {kinds.map((k) => FILE_TEXT[k]).join(" and ")} should be read</h2>
      <p className="muted">
        The code read the columns but could not prove the reading is right. Pick what each column holds. Your choice is
        checked again before anything is matched, and this layout is remembered in this browser.
      </p>
      {kinds.map((k) => {
        const a = asks[k]!;
        return (
          <div key={k} className="map-file">
            <h3>Your {FILE_TEXT[k]}</h3>
            {a.problems.length > 0 && (
              <ul className="hint">{a.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
            )}
            <div className="eval-scroll" tabIndex={0}>
              <table className="mini-table map-table">
                <caption className="sr-only">Columns of the {FILE_TEXT[k]} and the first rows</caption>
                <thead>
                  <tr>
                    {a.header.map((h, j) => (
                      <th key={j} scope="col">
                        <span className="map-head">{h || `Column ${j + 1}`}</span>
                        <select id={`map-${k}-${j}`} aria-label={`What column ${h || j + 1} holds`} value={roles[k][j]}
                          onChange={(e) => setRoles((p) => ({ ...p, [k]: p[k].map((r, i) => (i === j ? e.target.value : r)) }))}>
                          {a.roles.map((r) => <option key={r} value={r}>{ROLE_TEXT[r] ?? r}</option>)}
                        </select>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {a.sample.map((row, i) => (
                    <tr key={i}>{a.header.map((_, j) => <td key={j}>{row[j]}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
            <label className="map-order">
              Dates are written as{" "}
              <select id={`map-${k}-order`} value={order[k]} onChange={(e) => setOrder((p) => ({ ...p, [k]: e.target.value }))}>
                <option value="">Work it out</option>
                <option value="dmy">day / month / year</option>
                <option value="mdy">month / day / year</option>
                <option value="ymd">year - month - day</option>
              </select>
            </label>
          </div>
        );
      })}
      <div className="panel-foot">
        <button className="primary big" disabled={busy}
          onClick={() => onConfirm(Object.fromEntries(kinds.map((k) => [k, { roles: roles[k], date_order: order[k] || null }])))}>
          Use this reading and match
        </button>
        <button disabled={busy} onClick={onCancel}>Choose other files</button>
      </div>
    </section>
  );
}
