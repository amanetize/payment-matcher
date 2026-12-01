import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AUTHOR, SITE_URL as SITE } from "./site";
const DESCRIPTION =
  "Find out which invoice each bank payment is for. Upload your invoice list and bank statement: it matches the payments it can prove, including TDS short pays and lump sums, and lists the rest for you to check.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "Payment Matcher", template: "%s | Payment Matcher" },
  description: DESCRIPTION,
  applicationName: "Payment Matcher",
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    url: "/",
    siteName: "Payment Matcher",
    title: "Payment Matcher: which invoice is this payment for?",
    description: DESCRIPTION,
    locale: "en_IN",
  },
  twitter: {
    card: "summary_large_image",
    title: "Payment Matcher",
    description: DESCRIPTION,
  },
  robots: { index: true, follow: true },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  colorScheme: "light",
  themeColor: "#f6f6f3",
};

// Structured data so search and AI tools can tell what this is and who made it.
const sameAs = [AUTHOR.github, AUTHOR.linkedin].filter(Boolean);
const JSON_LD = {
  "@context": "https://schema.org",
  "@type": "WebApplication",
  name: "Payment Matcher",
  url: SITE + "/",
  description: DESCRIPTION,
  applicationCategory: "FinanceApplication",
  operatingSystem: "Any (runs in the browser)",
  inLanguage: "en-IN",
  isAccessibleForFree: true,
  offers: { "@type": "Offer", price: "0", priceCurrency: "INR" },
  author: { "@type": "Person", name: AUTHOR.name, url: AUTHOR.github, sameAs, ...(AUTHOR.email ? { email: AUTHOR.email } : {}) },
};

// Applies a saved light/dark choice before first paint, so there is no flash of the wrong theme.
// Light is the default whatever the system setting; only a saved "dark" switches.
const THEME_SCRIPT = `try{if(localStorage.getItem("pm-theme")==="dark")document.documentElement.dataset.theme="dark"}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <link rel="preload" href="/fonts/ibm-plex-sans-latin.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
        <link rel="preload" href="/fonts/ibm-plex-serif-500-latin.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </head>
      <body>
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(JSON_LD).replace(/</g, "\\u003c") }} />
        {children}
      </body>
    </html>
  );
}
