import Link from "next/link";
import { AUTHOR } from "./site";

// The bar at the bottom of every page: who built it and how to reach them.
export default function SiteFooter({ current }: { current: "home" | "eval" }) {
  return (
    <footer className="site-footer">
      <div className="wrap-in foot">
        <p>
          Built by {AUTHOR.name} as a take-home project.{" "}
          {current === "home" ? <Link href="/eval">How accurate is it?</Link> : <Link href="/">Back to the matcher</Link>}
        </p>
        <ul className="foot-links" aria-label="Contact">
          <li><a href={AUTHOR.github} rel="me">GitHub</a></li>
          {AUTHOR.linkedin && <li><a href={AUTHOR.linkedin} rel="me">LinkedIn</a></li>}
          {AUTHOR.email && <li><a href={`mailto:${AUTHOR.email}`}>{AUTHOR.email}</a></li>}
        </ul>
      </div>
    </footer>
  );
}
