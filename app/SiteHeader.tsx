import Link from "next/link";
import ThemeToggle from "./ThemeToggle";

// The bar at the top of every page: name, the two places to go, and the theme switch.
export default function SiteHeader({ current }: { current: "home" | "eval" }) {
  return (
    <header className="topbar">
      <div className="topbar-in">
        <Link className="brand" href="/" aria-label="Payment Matcher, home">
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
            <rect x="1" y="3" width="9" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
            <rect x="12" y="3" width="9" height="16" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
            <path d="M4 8h3M4 11h3M15 8h3M15 11h3M8.5 14.5h5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
          <span>Payment Matcher</span>
        </Link>
        <nav className="topnav" aria-label="Main">
          <Link href="/#how" className="hide-sm">How it works</Link>
          <Link href="/eval" aria-current={current === "eval" ? "page" : undefined}>Accuracy</Link>
          <ThemeToggle />
        </nav>
      </div>
    </header>
  );
}
