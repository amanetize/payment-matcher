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
  status: Status;
  stage: number | null;
  confidence: number;
  allocations: Allocation[];
  suggestions: Suggestion[];
  reason: string;
  llm?: { ok: boolean; error?: string };
};

// Invoice amount here is the CSV text in rupees, e.g. "12000.00".
export type InvoiceInfo = Record<string, { customer: string; date: string; amount: string }>;

export type MatchResponse = {
  summary: Record<Status, number>;
  results: Result[];
  invoices: InvoiceInfo;
  llm: { requested: boolean; used: boolean; note: string; model?: string; calls?: number; failures?: number; skipped?: number };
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
