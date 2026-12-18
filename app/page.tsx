"use client";

// Home page: pick a sample (or upload two files in any layout), send them to /api/match, show the results.
// The matching itself happens in Python (api/match.py). This page only loads data and displays it.

import { useEffect, useRef, useState } from "react";
import Results from "./Results";
import MappingScreen from "./MappingScreen";
import ThemeToggle from "./ThemeToggle";
import SiteHeader from "./SiteHeader";
import SiteFooter from "./SiteFooter";
import type { AnswerKey, FileKind, LayoutTemplate, LearnedAlias, MappingAsk, MatchResponse, PersonMapping, Status } from "./types";
import { STATUS_TEXT, aliasKey, loadAliases, loadTemplates, saveAliases, saveTemplates, scrollBehavior } from "./types";

const SAMPLES = [
  { id: "tier1", name: "Clean", invoices: 150, customers: 10, detail: "One payment per invoice, usually with the invoice number in the bank reference." },
  { id: "tier2", name: "Typical", invoices: 300, customers: 20, detail: "References missing, several invoices paid at once, payer names misspelled." },
  { id: "tier3", name: "Hard", invoices: 500, customers: 30, detail: "TDS and short pays, part payments, advances, and invoices with the same amount." },
];

// An uploaded file as sent to the API: CSV as text, Excel as base64.
type FilePayload = { name: string; text?: string; b64?: string };

async function readPayload(f: File): Promise<FilePayload> {
  if (/\.xlsx?$/i.test(f.name)) {
    const bytes = new Uint8Array(await f.arrayBuffer());
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return { name: f.name, b64: btoa(bin) };
  }
  return { name: f.name, text: await f.text() };
}

type Run = {
  invoices: string; bank: string; label: string; key: AnswerKey | null; sample?: string;
  files?: Record<FileKind, FilePayload>; mappings?: Partial<Record<FileKind, PersonMapping>>;
};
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
  const [templates, setTemplates] = useState<LayoutTemplate[]>([]); // file layouts confirmed in this browser
  const [mapAsk, setMapAsk] = useState<{ run: Run; asks: Partial<Record<FileKind, MappingAsk>> } | null>(null);
  const resultsRef = useRef<HTMLDivElement>(null);
  const pickerRef = useRef<HTMLElement>(null);

  // Payer names learned from earlier reviews live in this browser only.
  useEffect(() => setAliasesState(loadAliases()), []);
  useEffect(() => setTemplates(loadTemplates()), []);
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
          ...(r.files
            ? { bank_file: r.files.statement, invoices_file: r.files.invoices, mappings: r.mappings ?? {} }
            : { invoices_csv: r.invoices, bank_csv: r.bank }),
          use_llm: useLlm, templates,
          aliases: aliases.map(({ payer, customer_id, customer_name }) => ({ payer, customer_id, customer_name })),
        }),
      });
      const body = await res.json().catch(() => ({ error: `The server returned an error (${res.status}).` }));
      if (!res.ok) throw new Error(body.error || `The server returned an error (${res.status}).`);
      if ((body as MatchResponse).needs_mapping) {
        setMapAsk({ run: r, asks: (body as MatchResponse).needs_mapping! });
        setData(null);
        setRun(null);
        setAnnounce("The file layout needs your check before matching.");
        requestAnimationFrame(() => {
          document.getElementById("map-title")?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
          document.getElementById("map-title")?.focus({ preventScroll: true });
        });
        return;
      }
      setMapAsk(null);
      const learnedLayouts = (body as MatchResponse).templates_learned ?? [];
      if (learnedLayouts.length) {
        const next = [...templates.filter((t) => !learnedLayouts.some((n) => n.fingerprint === t.fingerprint)), ...learnedLayouts];
        setTemplates(next);
        saveTemplates(next);
      }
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
    const [inv, bank] = await Promise.all([readPayload(invoiceFile), readPayload(bankFile)]);
    await runMatch({ invoices: "", bank: "", label: bankFile.name, key: null, files: { statement: bank, invoices: inv } });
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
                  anything into the bank reference. Give this tool your invoice list and bank statement, and it works out
                  which payment settled which invoice, or tells you when it can&apos;t be sure.
                </p>
                <div className="cta">
                  <button className="primary big" onClick={() => { setSource("sample"); pickerRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }); }}>
                    Try it with sample data <Arrow />
                  </button>
                  <button className="linkish" onClick={openUpload}>or use your own files</button>
                </div>
                <p className="fineprint">A demo with synthetic sample data. Not connected to any bank.</p>
              </div>

              <figure className="shot">
                {/* Screenshots of the real results screen after matching the Hard sample, one per theme. Retake them if that screen changes. */}
                <img className="shot-light" src="/shots/results-light.webp" width={1200} height={928} fetchPriority="high"
                  alt="The results screen after matching the Hard sample: 177 of 327 payments matched, 128 waiting in a Needs your check list, each with a suggested invoice and the reason." />
                <img className="shot-dark" src="/shots/results-dark.webp" width={1200} height={928} loading="lazy" alt="" />
                <figcaption>The results screen after matching the Hard sample. Real output, not a mock-up.</figcaption>
              </figure>
            </section>

            <section className="how" id="how" aria-labelledby="how-title">
              <h2 id="how-title">How it works</h2>
              <ol className="steps">
                <li>
                  <p><b>Add two CSV files:</b> your open invoices and a bank statement export. No files handy? Pick a sample below.</p>
                </li>
                <li>
                  <p>
                    <b>The code matches what it can prove.</b> It reads the payer and any invoice number in each bank
                    reference, then looks for invoices that add up to the amount, allowing for TDS and bank charges. Each
                    payment ends up in one of three groups:
                  </p>
                  <dl className="outcomes">
                    <dt className="auto">{STATUS_TEXT.auto}</dt>
                    <dd>One clear payer, and the amounts agree to the rupee. Applied for you.</dd>
                    <dt className="review">{STATUS_TEXT.review}</dt>
                    <dd>Two answers fit, the payment is short or partial, or the payer is unclear.</dd>
                    <dt className="unmatched">{STATUS_TEXT.unmatched}</dt>
                    <dd>Refunds, interest, and credits that no invoice fits.</dd>
                  </dl>
                </li>
                <li>
                  <p><b>You decide the unsure ones.</b> Each comes with up to three suggested invoices and the reason for each. Nothing unsure is applied without you.</p>
                </li>
                <li>
                  <p><b>Download</b> a matches file for your books and the list of invoices still unpaid.</p>
                </li>
              </ol>
            </section>
          </>
        )}

        {workspace ? (
          <div className="runbar">
            <span>
              <span className="muted">Data:</span> <b>{(busy ? attempt : run)?.label}</b>
              {data && run && !busy && <span className="muted">, {data.results.length} payments against {Object.keys(data.invoices).length} invoices</span>}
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
                          <span className="muted">{s.invoices} invoices from {s.customers} customers{m ? `, ${m.auto + m.review + m.unmatched} payments` : ""}</span>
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
                  Your invoice list and bank statement as CSV or Excel (.xlsx), in your bank&apos;s or accounting tool&apos;s
                  own layout. The columns are recognised and checked against the running balance; if that is not
                  possible, you confirm them once. Example files: <a href="/samples/tier2/invoices.csv">invoices.csv</a>,{" "}
                  <a href="/samples/tier2/bank.csv">bank.csv</a>. Processed for this request only and never stored.
                </p>
                <div className="drops">
                  <label className={`drop ${invoiceFile ? "has" : ""}`}>
                    <span className="drop-title">{invoiceFile ? invoiceFile.name : "1. Invoice list"}</span>
                    <span className="hint">{invoiceFile ? "Ready. Click to change." : "Invoice number, customer, date, amount"}</span>
                    <input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                      onChange={(e) => setInvoiceFile(e.target.files?.[0] ?? null)} />
                  </label>
                  <label className={`drop ${bankFile ? "has" : ""}`}>
                    <span className="drop-title">{bankFile ? bankFile.name : "2. Bank statement"}</span>
                    <span className="hint">{bankFile ? "Ready. Click to change." : "As downloaded from your bank"}</span>
                    <input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                      onChange={(e) => setBankFile(e.target.files?.[0] ?? null)} />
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
                      <span className="muted">No model key is set, so only the code runs. <a href="/eval">See how the AI step scored</a> on validation data.</span>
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

        {!busy && mapAsk && (
          <MappingScreen key={JSON.stringify(Object.keys(mapAsk.asks))} asks={mapAsk.asks} busy={busy}
            onConfirm={(m) => runMatch({ ...mapAsk.run, mappings: { ...mapAsk.run.mappings, ...m } })}
            onCancel={() => { setMapAsk(null); changeData(); }} />
        )}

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
      <SiteFooter current="home" />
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
