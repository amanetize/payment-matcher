"use client";

// A short guided tour for first-time visitors. It spotlights one element per step and explains it.
// No library: a fixed highlight box around the target and a small card next to it (docked to the
// bottom of the screen on phones). Step 1 runs the Hard sample so the later steps have results to point at.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { scrollBehavior } from "./types";

export type TourStep = {
  target: string; // CSS selector of the element to highlight
  title: string;
  body: string;
  next?: string; // label of the Next button
  wait?: number; // how long to wait for the target to appear, in ms
};

export const TOUR_STEPS: TourStep[] = [
  {
    target: ".cta",
    title: "Start with a sample",
    body: "The Hard sample has short pays, part payments, lump sums and look-alike amounts. Press Next and the tour runs it for you.",
    next: "Run it",
  },
  {
    target: ".kpis",
    wait: 70000, // a run with the AI step on can take up to a minute
    title: "Read the headline first",
    body: "Auto matches are already applied. Review items need a person. Unmatched credits are not invoice payments. Click a tile to filter the list to it.",
  },
  {
    target: "tr.row.review",
    title: "Decide the unclear ones",
    body: "Click any row to see the bank line next to up to three suggestions, with the gap on each invoice. Accept one, or reject them all. Nothing in review is applied until you say so. Accepting one for an unclear payer also teaches the matcher that name for next time.",
  },
  {
    target: ".viewswitch",
    title: "See it from the invoice side",
    body: "Invoices shows what each invoice has received, what is still outstanding, and which payment paid it. It updates as you decide.",
  },
  {
    target: ".export",
    title: "Take the result with you",
    body: "Export the matches, including your decisions, and the invoices still open, as CSV. Decisions live in this tab only, so export before you leave.",
    next: "Done",
  },
];

const PAD = 8;

function waitFor(selector: string, ms = 15000): Promise<Element | null> {
  return new Promise((resolve) => {
    const t0 = Date.now();
    const tick = () => {
      const el = document.querySelector(selector);
      if (el || Date.now() - t0 > ms) return resolve(el);
      setTimeout(tick, 120);
    };
    tick();
  });
}

export default function Tour({ open, onClose, onRunSample }: {
  open: boolean;
  onClose: () => void;
  onRunSample: () => Promise<void> | void;
}) {
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [waiting, setWaiting] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);
  const step = TOUR_STEPS[i];

  const measure = useCallback(() => {
    const el = document.querySelector(step.target);
    setRect(el ? el.getBoundingClientRect() : null);
  }, [step]);

  // Bring the target into view, then measure it. Re-measure on scroll and resize.
  useLayoutEffect(() => {
    if (!open) return;
    let cancelled = false;
    (async () => {
      setWaiting(true);
      const el = await waitFor(step.target, step.wait);
      if (cancelled) return;
      setWaiting(false);
      if (el) {
        // Phones dock the card at the bottom, so put the target just under the top bar instead of centring it.
        if (window.innerWidth <= 640) {
          window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 72, behavior: scrollBehavior() });
        } else {
          el.scrollIntoView({ block: "center", behavior: scrollBehavior() });
        }
        setTimeout(() => !cancelled && measure(), 420);
      }
      measure();
      cardRef.current?.focus();
    })();
    const on = () => measure();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => {
      cancelled = true;
      window.removeEventListener("scroll", on);
      window.removeEventListener("resize", on);
    };
  }, [open, i, step, measure]);

  // Remember what had focus so closing the tour puts the keyboard back where it was.
  useEffect(() => {
    if (open) {
      setI(0);
      returnFocus.current = document.activeElement as HTMLElement | null;
    }
  }, [open]);

  const finish = useCallback(() => {
    try { localStorage.setItem("pm-tour-done", "1"); } catch {}
    onClose();
    const back = returnFocus.current;
    requestAnimationFrame(() => (back && back !== document.body && document.contains(back) ? back : document.getElementById("main"))?.focus({ preventScroll: true }));
  }, [onClose]);

  const next = useCallback(async () => {
    if (i === 0 && !document.querySelector(".kpis")) {
      setWaiting(true);
      await onRunSample();
    }
    if (i === TOUR_STEPS.length - 1) return finish();
    setI(i + 1);
  }, [i, onRunSample, finish]);

  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => {
      // The tour is modal: keep Tab inside the card.
      if (e.key === "Tab" && cardRef.current) {
        const items = [...cardRef.current.querySelectorAll<HTMLElement>("button:not(:disabled)")];
        if (!items.length) return;
        const first = items[0], last = items[items.length - 1];
        const inside = cardRef.current.contains(document.activeElement);
        if (e.shiftKey && (document.activeElement === first || !inside)) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && (document.activeElement === last || !inside)) { e.preventDefault(); first.focus(); }
        return;
      }
      if (e.key === "Escape") finish();
      else if (e.key === "ArrowRight" && !(e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement)) next();
      else if (e.key === "ArrowLeft" && i > 0) setI(i - 1);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [open, i, next, finish]);

  if (!open) return null;

  // Place the card below the target if there is room, else above. Phones get a bottom sheet (CSS).
  const vw = typeof window !== "undefined" ? window.innerWidth : 1200;
  const vh = typeof window !== "undefined" ? window.innerHeight : 800;
  const cardW = Math.min(360, vw - 32);
  // Positioned with transforms, not top/left, so moving between steps is not counted as layout shift.
  let top: number, left: number;
  if (rect) {
    const below = rect.bottom + PAD + 12;
    const roomBelow = vh - below;
    top = roomBelow > 230 ? below : Math.max(16, rect.top - PAD - 12 - 220);
    left = Math.min(Math.max(16, rect.left), vw - cardW - 16);
  } else {
    top = vh / 2 - 110;
    left = (vw - cardW) / 2;
  }
  const style = { "--x": `${left}px`, "--y": `${top}px`, width: cardW } as React.CSSProperties;

  return (
    <div className="tour" role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-body">
      {rect ? (
        <div
          className="tour-spot"
          style={{ transform: `translate(${rect.left - PAD}px, ${rect.top - PAD}px)`, width: rect.width + PAD * 2, height: rect.height + PAD * 2 }}
        />
      ) : (
        <div className="tour-dim" />
      )}
      <div className="tour-card" style={style} ref={cardRef} tabIndex={-1}>
        <div className="tour-meta">
          <span>Step {i + 1} of {TOUR_STEPS.length}</span>
          <button className="tour-x" onClick={finish}>Skip tour</button>
        </div>
        <h2 id="tour-title">{step.title}</h2>
        <p id="tour-body">{step.body}</p>
        <div className="tour-foot">
          <span className="tour-dots" aria-hidden>
            {TOUR_STEPS.map((_, k) => <i key={k} className={k === i ? "on" : ""} />)}
          </span>
          <span className="tour-btns">
            {i > 0 && <button onClick={() => setI(i - 1)}>Back</button>}
            <button className="primary" onClick={next} disabled={waiting && i > 0}>
              {waiting && i === 0 ? <span className="spinner light" aria-hidden /> : null}
              {step.next ?? "Next"}
            </button>
          </span>
        </div>
      </div>
    </div>
  );
}
