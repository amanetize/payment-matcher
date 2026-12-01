import type { Metadata, Viewport } from "next";
import "./globals.css";

const SITE = "https://payment-matcher-six.vercel.app";
const DESCRIPTION =
  "Find out which invoice each bank payment is for. Upload your invoice list and bank statement: it matches the payments it can prove, including TDS short pays and lump sums, and lists the rest for you to check.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "Payment Matcher", template: "%s · Payment Matcher" },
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
  colorScheme: "light dark",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f6f3" },
    { media: "(prefers-color-scheme: dark)", color: "#101112" },
  ],
};

// Applies a saved light/dark choice before first paint, so there is no flash of the wrong theme.
const THEME_SCRIPT = `try{var t=localStorage.getItem("pm-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <link rel="preload" href="/fonts/ibm-plex-sans-latin.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </head>
      <body>{children}</body>
    </html>
  );
}
