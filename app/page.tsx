"use client";

// Home page: pick a sample (or upload two CSVs), send them to /api/match, show the results.
// The matching itself happens in Python (api/match.py). This page only loads data and displays it.

import { useEffect, useRef, useState } from "react";
import Results from "./Results";
import ThemeToggle from "./ThemeToggle";
import SiteHeader from "./SiteHeader";
import type { AnswerKey, LearnedAlias, MatchResponse, Status } from "./types";
import { STATUS_TEXT, aliasKey, loadAliases, saveAliases, scrollBehavior } from "./types";

const SAMPLES = [
  { id: "tier1", name: "Clean", size: "150 invoices · 10 customers", detail: "One payment per invoice, usually with the invoice number in the bank reference." },
  { id: "tier2", name: "Typical", size: "300 invoices · 20 customers", detail: "References missing, several invoices paid at once, payer names misspelled." },
  { id: "tier3", name: "Hard", size: "500 invoices · 30 customers", detail: "TDS and short pays, part payments, advances, and invoices with the same amount." },
];

// Four real rows from the Hard sample, shown in the hero so a first-time visitor sees the output before running anything.
const PREVIEW: { payer: string; narration: string; amount: string; status: Status; to: string; why: string }[] = [
  { payer: "Menon Logistics", narration: "NEFT-SBINN2628…-INV 1025", amount: "21,122.00", status: "auto", to: "INV-1025", why: "Invoice number is in the bank reference and the amount is exact" },
  { payer: "Sinha Glass Works", narration: "IMPS/P2A/…/SINHAGLASSWORKS/SETTLEMENT", amount: "51,830.00", status: "auto", to: "INV-1024 + INV-1028", why: "One transfer that pays two invoices to the rupee" },
  { payer: "Kulkarni Dairy", narration: "NEFT-PUNBN6581…-KULKARNIDAIRY-DUES", amount: "40,770.00", status: "review", to: "INV-1009, probably", why: "Looks like the invoice less 1% TDS, but that rate isn't confirmed" },
  { payer: "IRCTC refund", narration: "REFUND/IRCTC/7565491459", amount: "13,283.63", status: "unmatched", to: "None", why: "A refund, not a customer paying an invoice" },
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
type Mix = Record<Status, number>;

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
  const [source, setSource] = useState<"sample" | "upload">("sample");
  const [sample, setSample] = useState("tier3");
  const [mix, setMix] = useState<Record<string, Mix>>({});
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
    setSource("upload");
    requestAnimationFrame(() => pickerRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));
  }

  const workspace = busy || Boolean(data && run);
  const chosen = SAMPLES.find((x) => x.id === sample)!;

  function changeData() {
    setData(null);
    setRun(null);
    setError("");
    requestAnimationFrame(() => pickerRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));
  }

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <SiteHeader current="home" />

      <main className="wrap" id="main" tabIndex={-1}>
        <p className="sr-only" role="status" aria-live="polite">{announce}</p>

        {!workspace && (
          <>
            <section className="hero">
              <div className="hero-copy">
                <h1>Which invoice is this payment for?</h1>
                <p className="lede">
                  Customers pay three invoices in one transfer, deduct TDS, pay part now and part later, and type
                  anything into the bank reference. Give this tool your invoice list and bank statement. It matches the
                  payments it can prove and lists the rest for you to check.
                </p>
                <div className="cta">
                  <button className="primary big" onClick={() => { setSource("sample"); pickerRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }); }}>
                    Try it with sample data <Arrow />
                  </button>
                  <button className="ghost big" onClick={openUpload}>Use my own files</button>
                </div>
                <p className="fineprint">Demo with synthetic data. Not connected to any bank. Uploaded files are not stored.</p>
              </div>

              <figure className="preview" aria-label="Example: four bank payments and what the matcher did with each">
                <figcaption>
                  <span>Four payments from the Hard sample</span>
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
                      </div>
                      <span className="pv-why">{p.why}</span>
                    </li>
                  ))}
                </ul>
              </figure>
            </section>

            <section className="how" id="how" aria-labelledby="how-title">
              <h2 id="how-title">How it works</h2>
              <ol className="steps">
                <li>
                  <b>Add two files</b>
                  <span>Your open invoices and a bank statement export, both as CSV. Or use one of the samples below.</span>
                </li>
                <li>
                  <b>It reads every credit</b>
                  <span>It finds the payer and any invoice number in the bank reference, then looks for invoices that add up to the amount, including short pays after TDS or bank charges.</span>
                </li>
                <li>
                  <b>You check the unsure ones</b>
                  <span>Payments it can&apos;t prove wait for you, each with up to three suggestions and the reason. Nothing unsure is applied.</span>
                </li>
                <li>
                  <b>Download the result</b>
                  <span>A matches file for your books, and the invoices that are still unpaid, ready to chase.</span>
                </li>
              </ol>
              <dl className="outcomes">
                <div>
                  <dt><span className="badge auto">{STATUS_TEXT.auto}</span></dt>
                  <dd>The payer is clear and the amount adds up exactly to one invoice or a set of invoices. Applied for you.</dd>
                </div>
                <div>
                  <dt><span className="badge review">{STATUS_TEXT.review}</span></dt>
                  <dd>More than one answer fits, the payment is short or partial, or the payer is unclear. You decide.</dd>
                </div>
                <div>
                  <dt><span className="badge unmatched">{STATUS_TEXT.unmatched}</span></dt>
                  <dd>Refunds, interest and other credits that are not invoice payments, or payments no invoice fits.</dd>
                </div>
              </dl>
            </section>
          </>
        )}

        {workspace ? (
          <div className="runbar">
            <span>
              <span className="muted">Data:</span> <b>{(busy ? attempt : run)?.label}</b>
              {data && run && !busy && <span className="muted"> · {data.results.length} payments · {Object.keys(data.invoices).length} invoices</span>}
            </span>
            <button disabled={busy} onClick={changeData}>Change data</button>
          </div>
        ) : (
          <section className="picker" id="start" ref={pickerRef} aria-labelledby="picker-title">
            <h2 id="picker-title">Choose your data</h2>
            <div className="source" role="tablist" aria-label="Data source">
              <button role="tab" aria-selected={source === "sample"} className={source === "sample" ? "on" : ""} onClick={() => setSource("sample")}>Sample data</button>
              <button role="tab" aria-selected={source === "upload"} className={source === "upload" ? "on" : ""} onClick={() => setSource("upload")}>My own files</button>
            </div>

            {source === "sample" ? (
              <div className="panel" role="tabpanel" aria-label="Sample data">
                <p className="hint">Synthetic but realistic. Each sample comes with an answer key, so the results show where the matcher was right.</p>
                <fieldset className="sample-list">
                  <legend className="sr-only">Pick a sample</legend>
                  {SAMPLES.map((s) => {
                    const m = mix[s.id];
                    return (
                      <label key={s.id} className={`sample-row ${sample === s.id ? "on" : ""}`}>
                        <input type="radio" name="sample" value={s.id} checked={sample === s.id} onChange={() => setSample(s.id)} />
                        <span className="sample-main">
                          <b>{s.name}</b>
                          <span className="muted">{s.size}{m ? ` · ${m.auto + m.review + m.unmatched} payments` : ""}</span>
                          <span className="sample-detail">{s.detail}</span>
                        </span>
                        <span className="sample-mix" aria-hidden="true">
                          {m && (["auto", "review", "unmatched"] as Status[]).map((k) => (
                            <span key={k} className={`seg ${k}`} style={{ flexGrow: m[k] }} />
                          ))}
                        </span>
                        {m && <span className="sample-mixtext">{m.review === 0 ? "Almost all match on their own" : `About ${Math.round((100 * m.review) / (m.auto + m.review + m.unmatched))}% need your check`}</span>}
                      </label>
                    );
                  })}
                </fieldset>
                <div className="panel-foot">
                  <button className="primary big" disabled={busy} onClick={() => runSample(sample)}>
                    Match the {chosen.name} sample <Arrow />
                  </button>
                </div>
              </div>
            ) : (
              <div className="panel" role="tabpanel" aria-label="My own files">
                <p className="hint">
                  Two CSV files with these columns. Example files: <a href="/samples/tier2/invoices.csv">invoices.csv</a>,{" "}
                  <a href="/samples/tier2/bank.csv">bank.csv</a>. Processed for this request only and never stored.
                </p>
                <div className="drops">
                  <label className={`drop ${invoiceFile ? "has" : ""}`}>
                    <span className="drop-title">{invoiceFile ? invoiceFile.name : "1. Invoices CSV"}</span>
                    <span className="hint">{invoiceFile ? "Ready. Click to change." : <code>{INVOICE_COLS.join(", ")}</code>}</span>
                    <input type="file" accept=".csv,text/csv" onChange={(e) => setInvoiceFile(e.target.files?.[0] ?? null)} />
                  </label>
                  <label className={`drop ${bankFile ? "has" : ""}`}>
                    <span className="drop-title">{bankFile ? bankFile.name : "2. Bank statement CSV"}</span>
                    <span className="hint">{bankFile ? "Ready. Click to change." : <>Credits only: <code>{BANK_COLS.join(", ")}</code></>}</span>
                    <input type="file" accept=".csv,text/csv" onChange={(e) => setBankFile(e.target.files?.[0] ?? null)} />
                  </label>
                </div>
                <div className="panel-foot">
                  <button className="primary big" disabled={busy || !invoiceFile || !bankFile} onClick={runUpload}>
                    Match my files <Arrow />
                  </button>
                </div>
              </div>
            )}

            <details className="options">
              <summary>
                <span>More options</span>
                <span className="muted">AI step{aliases.length ? `, ${aliases.length} learned payer name${aliases.length === 1 ? "" : "s"}` : ", learned payer names"}</span>
              </summary>
              <div className="options-body">
                {llmAvailable === null ? null : llmAvailable ? (
                  <label className="llm">
                    <input type="checkbox" checked={useLlm} disabled={busy} onChange={(e) => setUseLlm(e.target.checked)} />
                    <span>
                      <b>Ask an AI model about unclear payers and ties</b>
                      <span className="muted">
                        Up to 16 questions per run, so matching takes up to a minute. The model only picks between options the
                        code found, and code still checks every amount. Each answer is shown with its reasoning.
                      </span>
                    </span>
                  </label>
                ) : (
                  <p className="llm off">
                    <span>
                      <b>AI step is off on this site</b>
                      <span className="muted">No model key is set, so only the code runs. <a href="/eval">See how the AI step scored</a> on held-out data.</span>
                    </span>
                  </p>
                )}
                <LearnedPanel aliases={aliases} onRemove={(k) => setAliases((p) => p.filter((a) => aliasKey(a.payer) !== k))}
                  onClear={() => setAliases(() => [])} />
              </div>
            </details>
          </section>
        )}

        {error && (
          <div className="error" role="alert">
            <span>{error}</span>
            {attempt && !busy && <button onClick={() => runMatch(attempt)}>Try again</button>}
          </div>
        )}

        <div ref={resultsRef} className="anchor" />

        {busy && (
          <section className="loading" aria-busy="true" aria-label="Matching in progress">
            <div className="loading-row">
              <span className="spinner" aria-hidden />
              <b>Matching{useLlm ? " with the AI step" : ""}</b>
              <span className="muted">{elapsed}s</span>
            </div>
            <p className="hint">
              {useLlm ? "Questions to the model can take up to a minute." : "Usually takes a second or two."}
            </p>
            <div className="skeleton">
              {Array.from({ length: 5 }).map((_, i) => <span key={i} />)}
            </div>
          </section>
        )}

        {!busy && data && run && (
          <Results key={run.label + data.seconds} data={data} answers={run.key} label={run.label}
            setAliases={setAliases} newLearned={newLearned} onRerun={() => runMatch(run)} />
        )}
      </main>
      <footer className="site-footer">
        <div className="wrap-in">
          Code does all the matching and checks every amount. The AI step, when on, only picks between options the
          code already found. <a href="/eval">How accurate is it?</a>
        </div>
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
