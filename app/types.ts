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
  status: Status;
  stage: number | null;
  confidence: number;
  allocations: Allocation[];
  suggestions: Suggestion[];
  reason: string;
  llm?: { ok: boolean; error?: string };
};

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

export function sameAllocations(a: Allocation[], b: Allocation[]): boolean {
  const key = (x: Allocation[]) => x.map((y) => `${y.invoice_id}:${y.amount}`).sort().join("|");
  return key(a) === key(b);
}
