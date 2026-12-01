// Shapes of the JSON that /api/match returns. Amounts are integer paise (divide by 100 for rupees).

export type Status = "auto" | "review" | "unmatched";

export type Allocation = { invoice_id: string; amount: number };

export type Suggestion = {
  kind: string; // reference, exact_amount, single, lump_sum, deduction, partial, advance, ...
  customer_id: string | null;
  allocations: Allocation[];
  reason: string;
};

export type Result = {
  payment_id: string;
  date: string;
  amount: number;
  narration: string;
  payer: string;
  channel?: string;
  refs?: string[];
  payer_confident?: boolean;
  customer_id?: string | null; // the customer the payer name points at, when the name score clears the bar
  status: Status;
  stage: number | null;
  confidence: number;
  allocations: Allocation[];
  suggestions: Suggestion[];
  reason: string;
  llm?: LlmNote;
  alias?: { payer: string; customer_id: string; customer_name: string }; // set when a learned payer name was used
};

// What stage 4 did with one payment. code_suggestions are the code's options in the code's own order.
export type LlmNote = {
  ok: boolean;
  error?: string;
  job?: "payer_resolution" | "tie_break";
  verdict?: "auto" | "picked" | "reranked" | "kept" | "unsure";
  reason?: string;
  confidence?: string;
  customer_id?: string | null;
  customer_name?: string | null;
  ranking?: number[];
  code_suggestions?: Suggestion[];
  code_reason?: string;
};

// A payer name the reviewer confirmed by accepting a suggestion. Kept in this browser only.
export type LearnedAlias = { payer: string; customer_id: string; customer_name: string; learned_at: string; from_payment: string };

// Invoice amount here is the CSV text in rupees, e.g. "12000.00".
export type InvoiceInfo = Record<string, { customer: string; date: string; amount: string }>;

export type MatchResponse = {
  summary: Record<Status, number>;
  results: Result[];
  invoices: InvoiceInfo;
  llm: { requested: boolean; used: boolean; note: string; model?: string; calls?: number; failures?: number; skipped?: number; cap?: number };
  learned?: { sent: number; ignored: number; used: number };
  seconds: number;
};

// Answer key shipped with the sample datasets (synthetic data, so the right answer is known).
export type AnswerKey = Record<
  string,
  { scenario: string; expected_status: Status; allocations: Allocation[]; note: string }
>;

// What the reviewer decided for a payment. Index points into result.suggestions.
export type Decision = { kind: "accept"; index: number } | { kind: "reject" };

export function rupees(paise: number): string {
  return (paise / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

// Short form for headline numbers: ₹12.4 L, ₹1.2 Cr.
export function rupeesShort(paise: number): string {
  const r = paise / 100;
  if (r >= 1e7) return `₹${(r / 1e7).toFixed(2)} Cr`;
  if (r >= 1e5) return `₹${(r / 1e5).toFixed(1)} L`;
  return `₹${Math.round(r).toLocaleString("en-IN")}`;
}

export function toPaise(rupeeText: string): number {
  return Math.round(parseFloat(rupeeText.replace(/,/g, "")) * 100) || 0;
}

export function sameAllocations(a: Allocation[], b: Allocation[]): boolean {
  const key = (x: Allocation[]) => x.map((y) => `${y.invoice_id}:${y.amount}`).sort().join("|");
  return key(a) === key(b);
}

export function downloadCsv(name: string, rows: (string | number)[][]) {
  const csv = rows.map((row) => row.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

// Smooth scrolling only when the visitor has not asked for reduced motion.
export function scrollBehavior(): ScrollBehavior {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

// Same key the engine uses (engine/pipeline.py alias_key): upper case, letters and digits only.
export function aliasKey(payer: string): string {
  return payer.toUpperCase().replace(/[^A-Z0-9]+/g, " ").trim();
}

const ALIAS_STORE = "pm-aliases";

export function loadAliases(): LearnedAlias[] {
  try {
    const v = JSON.parse(localStorage.getItem(ALIAS_STORE) || "[]");
    return Array.isArray(v) ? v.filter((a) => a && typeof a.payer === "string" && typeof a.customer_id === "string") : [];
  } catch {
    return [];
  }
}

export function saveAliases(list: LearnedAlias[]) {
  try { localStorage.setItem(ALIAS_STORE, JSON.stringify(list)); } catch {}
}

// Plain-language names for the three engine statuses, used everywhere a status is shown.
export const STATUS_TEXT: Record<Status, string> = { auto: "Matched", review: "Needs your check", unmatched: "No invoice" };

// The one money formatter for UI text: ₹ with Indian digit grouping, e.g. ₹1,24,500.00.
export function inr(paise: number): string {
  return `₹${rupees(paise)}`;
}

// Whole rupees for amounts inside sentences, e.g. "₹67,74,766 is still due". Tables keep paise.
export function inrWhole(paise: number): string {
  return `₹${Math.round(paise / 100).toLocaleString("en-IN")}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// "2026-06-05" -> "05 Jun 2026" for display. Exports and search keep the ISO text.
export function humanDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  if (!m) return iso;
  const month = MONTHS[Number(m[2]) - 1];
  return month ? `${m[3]} ${month} ${m[1]}` : iso;
}
