import Link from "next/link";

export const metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <main id="main" className="wrap state-page">
      <p className="eyebrow">404</p>
      <h1>This page does not exist.</h1>
      <p className="muted">The matcher lives on the home page.</p>
      <Link className="button-link" href="/">Go to Payment Matcher</Link>
    </main>
  );
}
