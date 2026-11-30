"use client";

// Home page: pick a sample (or upload two CSVs), send them to /api/match, show the results.
// The matching itself happens in Python (api/match.py). This page only loads data and displays it.

import { useEffect, useRef, useState } from "react";
import Results from "./Results";
import type { AnswerKey, MatchResponse } from "./types";

const SAMPLES = [
  { id: "tier1", name: "Clean", size: "150 invoices · 10 customers", detail: "Mostly one payment per invoice, references present." },
  { id: "tier2", name: "Typical", size: "300 invoices · 20 customers", detail: "Missing references, lump sums, misspelled payer names." },
  { id: "tier3", name: "Hard", size: "500 invoices · 30 customers", detail: "Short pays, part payments, advances, look-alike amounts." },
];

const INVOICE_COLS = ["invoice_id", "customer_id", "customer_name", "invoice_date", "amount"];
const BANK_COLS = ["payment_id", "date", "narration", "amount"];

// Catch the common upload mistakes before a round trip: wrong file in the wrong slot, missing columns.
function checkHeader(text: string, needed: string[], label: string): string | null {
  const first = text.replace(/^﻿/, "").split(/\r?\n/)[0] ?? "";
  const cols = first.split(",").map((c) => c.trim().replace(/^"|"$/g, ""));
  const missing = needed.filter((c) => !cols.includes(c));
  return missing.length ? `The ${label} file is missing column(s): ${missing.join(", ")}.` : null;
}

type Run = { invoices: string; bank: string; label: string; key: AnswerKey | null; sample?: string };

export default function Home() {
  const [llmAvailable, setLlmAvailable] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [data, setData] = useState<MatchResponse | null>(null);
  const [run, setRun] = useState<Run | null>(null); // the run whose results are on screen
  const [attempt, setAttempt] = useState<Run | null>(null); // the last request, for "Try again"
  const [pending, setPending] = useState<string>("");
  const [invoiceFile, setInvoiceFile] = useState<File | null>(null);
  const [bankFile, setBankFile] = useState<File | null>(null);
  const resultsRef = useRef<HTMLDivElement>(null);

  // Ask the API once whether a model key is configured, so the checkbox can say so.
  useEffect(() => {
    fetch("/api/match")
      .then((r) => r.json())
      .then((d) => setLlmAvailable(Boolean(d.llm_available)))
      .catch(() => setLlmAvailable(false));
  }, []);

  // Elapsed-seconds counter while a request is running.
  useEffect(() => {
    if (!busy) return;
    const t0 = Date.now();
    setElapsed(0);
    const id = setInterval(() => setElapsed(Math.floor((Date.now() - t0) / 1000)), 500);
    return () => clearInterval(id);
  }, [busy]);

  async function runMatch(r: Run) {
    setError("");
    setBusy(true);
    setPending(r.sample ?? "upload");
    setAttempt(r);
    try {
      const res = await fetch("/api/match", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invoices_csv: r.invoices, bank_csv: r.bank, use_llm: useLlm }),
      });
      const body = await res.json().catch(() => ({ error: `The server returned an error (${res.status}).` }));
      if (!res.ok) throw new Error(body.error || `The server returned an error (${res.status}).`);
      setData(body);
      setRun(r);
      requestAnimationFrame(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg === "Failed to fetch" ? "Could not reach the server. Check your connection and try again." : msg);
    } finally {
      setBusy(false);
      setPending("");
    }
  }

  async function runSample(id: string, name: string) {
    try {
      const get = (f: string) =>
        fetch(`/samples/${id}/${f}`).then((r) => {
          if (!r.ok) throw new Error(`Could not load the ${name} sample.`);
          return r.text();
        });
      const [inv, bank, key] = await Promise.all([get("invoices.csv"), get("bank.csv"), get("answers.json")]);
      await runMatch({ invoices: inv, bank, label: `${name} sample`, key: JSON.parse(key).payments, sample: id });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function runUpload() {
    if (!invoiceFile || !bankFile) return setError("Choose both files first: one invoice list and one bank statement.");
    const [inv, bank] = await Promise.all([invoiceFile.text(), bankFile.text()]);
    const problem = checkHeader(inv, INVOICE_COLS, "invoices") ?? checkHeader(bank, BANK_COLS, "bank statement");
    if (problem) {
      setAttempt(null);
      return setError(problem);
    }
    await runMatch({ invoices: inv, bank, label: bankFile.name, key: null });
  }

  return (
    <main className="wrap">
      <header className="hero">
        <div>
          <p className="eyebrow">Accounts receivable · cash application</p>
          <h1>Payment Matcher</h1>
          <p className="lede">
            Works out which bank payment pays which invoice. Confident matches are applied automatically. Anything
            unclear goes to a review queue with the reason and up to three suggestions, so a person makes the call.
          </p>
        </div>
        <ol className="how">
          <li><b>Code matches</b><span>References, exact amounts, lump sums and short pays, checked to the paisa.</span></li>
          <li><b>You review</b><span>Accept a suggestion or reject it. Nothing unclear is applied silently.</span></li>
          <li><b>Export</b><span>Download the matches and the invoices still open as CSV.</span></li>
        </ol>
      </header>

      <section className="card">
        <h2>Choose data</h2>
        <div className="samples">
          {SAMPLES.map((s) => (
            <button
              key={s.id}
              className={`sample ${run?.sample === s.id && data ? "current" : ""}`}
              disabled={busy}
              onClick={() => runSample(s.id, s.name)}
            >
              <span className="sample-top">
                <strong>{s.name}</strong>
                {pending === s.id ? <span className="spinner" aria-hidden /> : <span className="go">Run →</span>}
              </span>
              <span className="size">{s.size}</span>
              <span>{s.detail}</span>
            </button>
          ))}
        </div>
        <p className="hint">Samples are synthetic and come with an answer key, so the page can show where the matcher agrees with it.</p>

        <details className="upload">
          <summary>Or upload your own two CSV files</summary>
          <div className="drops">
            <label className={`drop ${invoiceFile ? "has" : ""}`}>
              <span className="drop-title">Invoices</span>
              <span className="hint">{invoiceFile ? invoiceFile.name : INVOICE_COLS.join(", ")}</span>
              <input type="file" accept=".csv,text/csv" onChange={(e) => setInvoiceFile(e.target.files?.[0] ?? null)} />
            </label>
            <label className={`drop ${bankFile ? "has" : ""}`}>
              <span className="drop-title">Bank statement (credits only)</span>
              <span className="hint">{bankFile ? bankFile.name : BANK_COLS.join(", ")}</span>
              <input type="file" accept=".csv,text/csv" onChange={(e) => setBankFile(e.target.files?.[0] ?? null)} />
            </label>
          </div>
          <div className="upload-foot">
            <span className="hint">
              Format examples: <a href="/samples/tier2/invoices.csv">invoices.csv</a> and{" "}
              <a href="/samples/tier2/bank.csv">bank.csv</a>. Files are processed for this request only and not stored.
            </span>
            <button className="primary" disabled={busy || !invoiceFile || !bankFile} onClick={runUpload}>
              {pending === "upload" ? "Matching…" : "Match my files"}
            </button>
          </div>
        </details>

        <label className={`llm ${llmAvailable ? "" : "off"}`}>
          <input type="checkbox" checked={useLlm} disabled={!llmAvailable || busy} onChange={(e) => setUseLlm(e.target.checked)} />
          <span>
            Ask the model about unclear payers and ties
            <span className="hint">
              {llmAvailable
                ? " Limited calls per run. Code still checks every amount."
                : " Not configured on this deployment."}
            </span>
          </span>
        </label>

        {error && (
          <div className="error" role="alert">
            <span>{error}</span>
            {attempt && !busy && (
              <button onClick={() => runMatch(attempt)}>Try again</button>
            )}
          </div>
        )}
      </section>

      <div ref={resultsRef} className="anchor" />

      {busy && (
        <section className="card loading" aria-live="polite">
          <div className="loading-row">
            <span className="spinner" aria-hidden />
            <b>Matching{useLlm ? " with the model stage" : ""}…</b>
            <span className="muted">{elapsed}s</span>
          </div>
          <p className="hint">
            {useLlm ? "The model stage can take up to a minute." : "Code-only matching usually takes a second or two."}
          </p>
          <div className="skeleton">
            {Array.from({ length: 4 }).map((_, i) => <span key={i} />)}
          </div>
        </section>
      )}

      {!busy && data && run && (
        <Results key={run.label + data.seconds} data={data} answers={run.key} label={run.label} />
      )}

      {!busy && !data && !error && (
        <section className="card empty">
          <b>No results yet</b>
          <p className="muted">Run a sample above to see auto matches, the review queue and unmatched payments.</p>
        </section>
      )}

      <footer>
        Code does all the matching and checks every amount. The model, when used, only picks between options the
        code already found. Not connected to any bank or accounting system.
      </footer>
    </main>
  );
}
