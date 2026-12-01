"use client";

// Home page: pick a sample (or upload two CSVs), send them to /api/match, show the results.
// The matching itself happens in Python (api/match.py). This page only loads data and displays it.

import { useEffect, useRef, useState } from "react";
import Results from "./Results";
import ThemeToggle from "./ThemeToggle";
import Tour from "./Tour";
import type { AnswerKey, LearnedAlias, MatchResponse, Status } from "./types";
import { aliasKey, loadAliases, saveAliases, scrollBehavior } from "./types";

const SAMPLES = [
  { id: "tier1", name: "Clean", size: "150 invoices · 10 customers", detail: "Mostly one payment per invoice, with references in the narration." },
  { id: "tier2", name: "Typical", size: "300 invoices · 20 customers", detail: "Missing references, lump sums, misspelled payer names." },
  { id: "tier3", name: "Hard", size: "500 invoices · 30 customers", detail: "Short pays, part payments, advances, look-alike amounts." },
];

// Four real rows from the Hard sample, shown in the hero so a first-time visitor sees the output before running anything.
const PREVIEW: { payer: string; narration: string; amount: string; status: Status; to: string; why: string }[] = [
  { payer: "Menon Logistics", narration: "NEFT-SBINN2628…-INV 1025", amount: "21,122.00", status: "auto", to: "INV-1025", why: "Invoice named in narration, amount exact" },
  { payer: "Sinha Glass Works", narration: "IMPS/P2A/…/SINHAGLASSWORKS/SETTLEMENT", amount: "51,830.00", status: "auto", to: "INV-1024 + INV-1028", why: "One payment covering two invoices" },
  { payer: "Kulkarni Dairy", narration: "NEFT-PUNBN6581…-KULKARNIDAIRY-DUES", amount: "40,770.00", status: "review", to: "INV-1009?", why: "Total minus 1% deduction. Rate unconfirmed" },
  { payer: "IRCTC refund", narration: "REFUND/IRCTC/7565491459", amount: "13,283.63", status: "unmatched", to: "None", why: "Not an invoice payment" },
];
const STATUS_TEXT: Record<Status, string> = { auto: "Auto", review: "Review", unmatched: "Unmatched" };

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
type Mix = Record<Status, number>;

function Check() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" className="tick">
      <path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Arrow() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M3 8h10M9 4l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function Home() {
  const [llmAvailable, setLlmAvailable] = useState<boolean | null>(null);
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
  const [uploadOpen, setUploadOpen] = useState(false);
  const [mix, setMix] = useState<Record<string, Mix>>({});
  const [tourOpen, setTourOpen] = useState(false);
  const [announce, setAnnounce] = useState(""); // read out by screen readers via the status region
  const [aliases, setAliasesState] = useState<LearnedAlias[]>([]);
  const [sentKeys, setSentKeys] = useState<string[]>([]); // payer names the on-screen run already used
  const resultsRef = useRef<HTMLDivElement>(null);
  const pickerRef = useRef<HTMLElement>(null);

  // Payer names learned from earlier reviews live in this browser only.
  useEffect(() => setAliasesState(loadAliases()), []);
  const setAliases = (f: (prev: LearnedAlias[]) => LearnedAlias[]) =>
    setAliasesState((prev) => {
      const next = f(prev);
      saveAliases(next);
      return next;
    });
  const newLearned = aliases.filter((a) => !sentKeys.includes(aliasKey(a.payer))).length;

  // Ask the API once whether a model key is configured, so the toggle only shows when it can work.
  useEffect(() => {
    fetch("/api/match")
      .then((r) => r.json())
      .then((d) => setLlmAvailable(Boolean(d.llm_available)))
      .catch(() => setLlmAvailable(false));
  }, []);

  // What each sample contains, read from its answer key: how many payments should auto-match,
  // need a person, or are not invoice payments at all.
  useEffect(() => {
    SAMPLES.forEach((s) =>
      fetch(`/samples/${s.id}/answers.json`)
        .then((r) => r.json())
        .then((k: { payments: AnswerKey }) => {
          const m: Mix = { auto: 0, review: 0, unmatched: 0 };
          for (const p of Object.values(k.payments)) m[p.expected_status] += 1;
          setMix((prev) => ({ ...prev, [s.id]: m }));
        })
        .catch(() => {})
    );
  }, []);

  // First visit: open the tour once. Finishing or skipping it sets the flag.
  useEffect(() => {
    let seen = false;
    try { seen = localStorage.getItem("pm-tour-done") === "1"; } catch {}
    if (seen) return;
    const t = setTimeout(() => setTourOpen(true), 900);
    return () => clearTimeout(t);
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
    setAnnounce(`Matching the ${r.label}. This usually takes a few seconds.`);
    requestAnimationFrame(() => resultsRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));
    try {
      const res = await fetch("/api/match", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          invoices_csv: r.invoices, bank_csv: r.bank, use_llm: useLlm,
          aliases: aliases.map(({ payer, customer_id, customer_name }) => ({ payer, customer_id, customer_name })),
        }),
      });
      const body = await res.json().catch(() => ({ error: `The server returned an error (${res.status}).` }));
      if (!res.ok) throw new Error(body.error || `The server returned an error (${res.status}).`);
      setData(body);
      setRun(r);
      setSentKeys(aliases.map((a) => aliasKey(a.payer)));
      const s = (body as MatchResponse).summary;
      setAnnounce(`Results ready: ${s.auto} auto-matched, ${s.review} need review, ${s.unmatched} unmatched.`);
      requestAnimationFrame(() => {
        resultsRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
        document.getElementById("results-title")?.focus({ preventScroll: true });
      });
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg === "Failed to fetch" ? "Could not reach the server. Check your connection and try again." : msg);
      setAnnounce("");
      requestAnimationFrame(() => pickerRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));
    } finally {
      setBusy(false);
      setPending("");
    }
  }

  async function runSample(id: string) {
    const s = SAMPLES.find((x) => x.id === id)!;
    try {
      const get = (f: string) =>
        fetch(`/samples/${id}/${f}`).then((r) => {
          if (!r.ok) throw new Error(`Could not load the ${s.name} sample.`);
          return r.text();
        });
      const [inv, bank, key] = await Promise.all([get("invoices.csv"), get("bank.csv"), get("answers.json")]);
      await runMatch({ invoices: inv, bank, label: `${s.name} sample`, key: JSON.parse(key).payments, sample: id });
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

  function openUpload() {
    setUploadOpen(true);
    requestAnimationFrame(() => pickerRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));
  }

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="topbar">
        <div className="topbar-in">
          <span className="brand">
            <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
              <rect x="1" y="3" width="9" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <rect x="12" y="3" width="9" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <path d="M4 8h3M4 11h3M15 8h3M15 11h3M8.5 14.5h5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            Payment Matcher
          </span>
          <span className="topbar-right">
            <span className="topbar-note">Synthetic data · not connected to any bank</span>
            <a className="toplink" href="/eval">Evaluation</a>
            <button className="tour-open" onClick={() => setTourOpen(true)}>Take the tour</button>
            <ThemeToggle />
          </span>
        </div>
      </header>

      <main className="wrap" id="main" tabIndex={-1}>
        <p className="sr-only" role="status" aria-live="polite">{announce}</p>
        <section className="hero">
          <div className="hero-copy">
            <h1>Match every bank credit to the invoice it pays.</h1>
            <p className="lede">
              Upload an invoice list and a bank statement. Confident matches are applied automatically. Short pays,
              part payments and unclear payers go to a review queue with the reason and up to three suggestions, so a
              person makes the call.
            </p>
            <div className="cta">
              <button className="primary big" disabled={busy} onClick={() => runSample("tier3")}>
                {pending === "tier3" ? <span className="spinner light" aria-hidden /> : null}
                Run the Hard sample <Arrow />
              </button>
              <button className="ghost big" disabled={busy} onClick={openUpload}>Upload your CSVs</button>
            </div>
            <ul className="facts">
              <li><Check />Every amount checked to the paisa by code</li>
              <li><Check />Nothing uncertain is applied silently</li>
              <li><Check />Export matches and open invoices as CSV</li>
            </ul>
          </div>

          <figure className="preview" aria-label="Example output from the Hard sample">
            <figcaption>
              <span>Example output</span>
              <span className="muted">Hard sample, 4 of 327 payments</span>
            </figcaption>
            <ul>
              {PREVIEW.map((p) => (
                <li key={p.payer} className={`pv ${p.status}`}>
                  <div className="pv-top">
                    <span className="pv-payer">{p.payer}</span>
                    <span className="pv-amt">₹{p.amount}</span>
                  </div>
                  <code className="pv-narr">{p.narration}</code>
                  <div className="pv-bottom">
                    <span className={`badge ${p.status}`}>{STATUS_TEXT[p.status]}</span>
                    <span className="pv-to">{p.to}</span>
                    <span className="pv-why">{p.why}</span>
                  </div>
                </li>
              ))}
            </ul>
          </figure>
        </section>

        <section className="picker" ref={pickerRef} aria-labelledby="picker-title">
          <div className="picker-head">
            <h2 id="picker-title">Pick a dataset</h2>
            <p className="muted">
              Each sample is synthetic and ships with an answer key, so you can see where the matcher agrees with it.
            </p>
          </div>

          <div className="samples">
            {SAMPLES.map((s) => {
              const m = mix[s.id];
              const total = m ? m.auto + m.review + m.unmatched : 0;
              const current = run?.sample === s.id && data;
              return (
                <button
                  key={s.id}
                  className={`sample ${current ? "current" : ""}`}
                  disabled={busy}
                  onClick={() => runSample(s.id)}
                >
                  <span className="sample-top">
                    <strong>{s.name}</strong>
                    {pending === s.id ? <span className="spinner" aria-hidden /> : <span className="go">{current ? "Run again" : "Run"} <Arrow /></span>}
                  </span>
                  <span className="size">{s.size}{m ? ` · ${total} payments` : ""}</span>
                  <span className="detail">{s.detail}</span>
                  <span className="mix" aria-hidden={!m}>
                    <span className="mixbar">
                      {m && (["auto", "review", "unmatched"] as Status[]).map((k) => (
                        <span key={k} className={`seg ${k}`} style={{ flexGrow: m[k] }} />
                      ))}
                    </span>
                    {m ? (
                      <span className="mixlegend">
                        <span><i className="dot auto" />{m.auto} should auto-match</span>
                        <span><i className="dot review" />{m.review} need a person</span>
                        <span><i className="dot unmatched" />{m.unmatched} not invoices</span>
                      </span>
                    ) : (
                      <span className="mixlegend muted">Reading answer key…</span>
                    )}
                  </span>
                </button>
              );
            })}
          </div>

          <details className="upload" open={uploadOpen} onToggle={(e) => setUploadOpen((e.target as HTMLDetailsElement).open)}>
            <summary>
              <span>Use your own files</span>
              <span className="muted">Two CSVs: invoices and a bank statement</span>
            </summary>
            <div className="drops">
              <label className={`drop ${invoiceFile ? "has" : ""}`}>
                <span className="drop-title">{invoiceFile ? invoiceFile.name : "Invoices CSV"}</span>
                <span className="hint">{invoiceFile ? "Ready. Click to change." : INVOICE_COLS.join(", ")}</span>
                <input type="file" accept=".csv,text/csv" onChange={(e) => setInvoiceFile(e.target.files?.[0] ?? null)} />
              </label>
              <label className={`drop ${bankFile ? "has" : ""}`}>
                <span className="drop-title">{bankFile ? bankFile.name : "Bank statement CSV"}</span>
                <span className="hint">{bankFile ? "Ready. Click to change." : `Credits only: ${BANK_COLS.join(", ")}`}</span>
                <input type="file" accept=".csv,text/csv" onChange={(e) => setBankFile(e.target.files?.[0] ?? null)} />
              </label>
            </div>
            <div className="upload-foot">
              <span className="hint">
                Format examples: <a href="/samples/tier2/invoices.csv">invoices.csv</a>,{" "}
                <a href="/samples/tier2/bank.csv">bank.csv</a>. Processed for this request only, never stored.
              </span>
              <button className="primary" disabled={busy || !invoiceFile || !bankFile} onClick={runUpload}>
                {pending === "upload" ? "Matching…" : "Match my files"}
              </button>
            </div>
          </details>

          <div className="extras">
            {llmAvailable === null ? null : llmAvailable ? (
              <label className="llm">
                <input type="checkbox" checked={useLlm} disabled={busy} onChange={(e) => setUseLlm(e.target.checked)} />
                <span>
                  <b>Use the AI step for unclear payers and ties.</b>{" "}
                  <span className="muted">
                    Each AI decision is shown with its reasoning next to the code&apos;s options. Up to 16 calls per run, so
                    a run takes up to a minute. Code still checks every amount.
                  </span>
                </span>
              </label>
            ) : (
              <p className="llm off">
                <span>
                  <b>AI step: off on this deployment.</b>{" "}
                  <span className="muted">
                    No model key is set, so only the code stages run. <a href="/eval">See how the AI step scored</a> on held-out data.
                  </span>
                </span>
              </p>
            )}
            <LearnedPanel aliases={aliases} onRemove={(k) => setAliases((p) => p.filter((a) => aliasKey(a.payer) !== k))}
              onClear={() => setAliases(() => [])} />
          </div>

          {error && (
            <div className="error" role="alert">
              <span>{error}</span>
              {attempt && !busy && <button onClick={() => runMatch(attempt)}>Try again</button>}
            </div>
          )}
        </section>

        <div ref={resultsRef} className="anchor" />

        {busy && (
          <section className="card loading" aria-busy="true" aria-label="Matching in progress">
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
          <Results key={run.label + data.seconds} data={data} answers={run.key} label={run.label}
            setAliases={setAliases} newLearned={newLearned} onRerun={() => runMatch(run)} />
        )}

        <Tour open={tourOpen} onClose={() => setTourOpen(false)} onRunSample={() => runSample("tier3")} />

      </main>
      <footer className="site-footer wrap">
        Code does all the matching and checks every amount. The model, when used, only picks between options the
        code already found. Not connected to any bank or accounting system.
      </footer>
    </>
  );
}

// Payer names the reviewer has taught by accepting suggestions. Each one can be removed.
function LearnedPanel({ aliases, onRemove, onClear }: {
  aliases: LearnedAlias[]; onRemove: (key: string) => void; onClear: () => void;
}) {
  return (
    <details className="learned">
      <summary>
        <span>Learned payer names <span className="count">{aliases.length}</span></span>
        <span className="muted">
          {aliases.length ? "Used on every run in this browser" : "None yet. Accept a suggestion for an unclear payer to teach one."}
        </span>
      </summary>
      <div className="learned-body">
        <p className="hint">
          When you accept a suggestion for a payment whose payer the code could not place, the matcher remembers that
          payer name for that customer. Next run, that payer is treated as known, but invoices are still matched only
          when the amounts add up exactly. Stored in this browser only.
        </p>
        {aliases.length > 0 && (
          <>
            <ul className="alias-list">
              {aliases.map((a) => (
                <li key={aliasKey(a.payer)}>
                  <code>{a.payer}</code>
                  <span aria-hidden="true" className="muted">→</span>
                  <span>{a.customer_name} <span className="muted">({a.customer_id})</span></span>
                  <button className="mini" onClick={() => onRemove(aliasKey(a.payer))} aria-label={`Forget ${a.payer}`}>Forget</button>
                </li>
              ))}
            </ul>
            <button className="mini danger" onClick={onClear}>Forget all {aliases.length}</button>
          </>
        )}
      </div>
    </details>
  );
}
