"use client";

// Home page: pick a sample (or upload two CSVs), send them to /api/match, show the results.
// The matching itself happens in Python (api/match.py). This page only loads data and displays it.

import { useEffect, useState } from "react";
import Results from "./Results";
import type { AnswerKey, MatchResponse } from "./types";

const SAMPLES = [
  { id: "tier1", name: "Clean", detail: "150 invoices, 10 customers. Mostly one payment per invoice, references present." },
  { id: "tier2", name: "Typical", detail: "300 invoices, 20 customers. Missing references, lump sums, misspelled payer names." },
  { id: "tier3", name: "Hard", detail: "500 invoices, 30 customers. Short pays, part payments, advances, look-alike amounts." },
];

export default function Home() {
  const [llmAvailable, setLlmAvailable] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [data, setData] = useState<MatchResponse | null>(null);
  const [answers, setAnswers] = useState<AnswerKey | null>(null);
  const [label, setLabel] = useState("");
  const [invoiceFile, setInvoiceFile] = useState<File | null>(null);
  const [bankFile, setBankFile] = useState<File | null>(null);

  // Ask the API once whether a model key is configured, so the checkbox can say so.
  useEffect(() => {
    fetch("/api/match")
      .then((r) => r.json())
      .then((d) => setLlmAvailable(Boolean(d.llm_available)))
      .catch(() => setLlmAvailable(false));
  }, []);

  async function runMatch(invoicesCsv: string, bankCsv: string, name: string, key: AnswerKey | null) {
    setError("");
    setBusy(useLlm ? "Matching. The model stage can take up to a minute." : "Matching...");
    try {
      const res = await fetch("/api/match", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invoices_csv: invoicesCsv, bank_csv: bankCsv, use_llm: useLlm }),
      });
      const body = await res.json().catch(() => ({ error: `Server error ${res.status}` }));
      if (!res.ok) throw new Error(body.error || `Server error ${res.status}`);
      setData(body);
      setAnswers(key);
      setLabel(name);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }

  async function runSample(id: string, name: string) {
    const get = (f: string) => fetch(`/samples/${id}/${f}`).then((r) => r.text());
    const [inv, bank, key] = await Promise.all([get("invoices.csv"), get("bank.csv"), get("answers.json")]);
    await runMatch(inv, bank, `Sample: ${name}`, JSON.parse(key).payments);
  }

  async function runUpload() {
    if (!invoiceFile || !bankFile) return setError("Choose both files first.");
    await runMatch(await invoiceFile.text(), await bankFile.text(), `Your files: ${bankFile.name}`, null);
  }

  return (
    <main className="wrap">
      <header>
        <h1>Payment Matcher</h1>
        <p className="lede">
          Works out which bank payment pays which invoice. Confident matches are marked auto. Anything unclear
          goes to review with a reason and up to three suggestions. All data here is synthetic.
        </p>
      </header>

      <section className="card">
        <h2>1. Choose data</h2>
        <div className="samples">
          {SAMPLES.map((s) => (
            <button key={s.id} className="sample" disabled={!!busy} onClick={() => runSample(s.id, s.name)}>
              <strong>{s.name} sample</strong>
              <span>{s.detail}</span>
            </button>
          ))}
        </div>

        <details className="upload">
          <summary>Or upload your own two CSV files</summary>
          <p className="hint">
            Invoices: invoice_id, customer_id, customer_name, invoice_date, amount.
            Bank statement (credits only): payment_id, date, narration, amount.
            See the <a href="/samples/tier2/invoices.csv">invoice</a> and{" "}
            <a href="/samples/tier2/bank.csv">bank</a> samples for the format.
          </p>
          <label>
            Invoices <input type="file" accept=".csv" onChange={(e) => setInvoiceFile(e.target.files?.[0] ?? null)} />
          </label>
          <label>
            Bank statement <input type="file" accept=".csv" onChange={(e) => setBankFile(e.target.files?.[0] ?? null)} />
          </label>
          <button className="primary" disabled={!!busy} onClick={runUpload}>Match my files</button>
        </details>

        <label className={`llm ${llmAvailable ? "" : "off"}`}>
          <input type="checkbox" checked={useLlm} disabled={!llmAvailable} onChange={(e) => setUseLlm(e.target.checked)} />
          Ask the model about unclear payers and ties
          <span className="hint">
            {llmAvailable
              ? " (limited number of calls per run; code still checks every amount)"
              : " (not configured on this deployment)"}
          </span>
        </label>

        {busy && <p className="status">{busy}</p>}
        {error && <p className="error">{error}</p>}
      </section>

      {data && <Results key={label + data.seconds} data={data} answers={answers} label={label} />}

      <footer>
        Code does all the matching and checks every amount. The model, when used, only picks between options the
        code already found. Not connected to any bank or accounting system.
      </footer>
    </main>
  );
}
