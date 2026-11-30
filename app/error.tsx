"use client";

// Shown if the page itself crashes while rendering. API errors are handled inline on the page.
export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <main id="main" className="wrap state-page" role="alert">
      <p className="eyebrow">Something broke</p>
      <h1>The page hit an unexpected error.</h1>
      <p className="muted">Nothing was saved or sent anywhere. Reload to start again.</p>
      <button className="primary big" onClick={reset}>Reload the page</button>
    </main>
  );
}
